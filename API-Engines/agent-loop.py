"""OpenAI 兼容那一票（OpenAI / Qwen / Kimi / DeepSeek / 豆包）共用的工具循环。

为什么抽出来：这五家协议一模一样，工具循环要是各写一份，改一处就得改五遍，
改漏一个那家的工具就永远是哑的。这里只做「发请求 → 有 tool_calls 就执行 →
把结果塞回对话 → 再问」这一个循环，引擎文件只留 NAME / BASE_URL / MODEL。

工具从 API-Engines/tools 里取，权限由设置页那份配置控制，
模型看到的工具表 = 用户允许的那几个，不多不少。
"""

import importlib.util
import json
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent

_spec = importlib.util.spec_from_file_location("ae_tools_registry", HERE / "tools" / "registry.py")
registry = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(registry)

# ---------------- 可调常量：全部来自 config/params.json 的 agent-loop 节 ----------------
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))
import conf as _conf
_conf.apply(globals(), "agent-loop")
print(f"[AI] 工具循环就绪，最多 {MAX_TURNS} 轮")


def run(prompt, name, api_key, model, base_url, timeout=60, max_turns=MAX_TURNS):
    """问一句（中间可以调工具），拿回最终那段文字。出错把原因当回答返回。"""
    url = (base_url or "").rstrip("/") + "/chat/completions"
    messages = [{"role": "user", "content": prompt}]
    tools = registry.definitions()
    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"}
    print(f"[AI] {name} 提问：{len(prompt)} 字，模型 {model}，可用工具 {len(tools)} 个")

    for turn in range(max_turns):
        print(f"[AI] {name} 第 {turn + 1} 轮请求")
        body = {"model": model, "messages": messages, "stream": False}
        if tools:
            body["tools"] = tools
            body["tool_choice"] = "auto"
        try:
            req = urllib.request.Request(
                url,
                data=json.dumps(body).encode("utf-8"),
                headers=headers,
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            print(f"[ERR] {name} 返回 {e.code}")
            return f"（{name} 返回 {e.code}：{e.read().decode('utf-8', 'replace')[:300]}）"
        except Exception as e:
            print(f"[ERR] {name} 调用失败：{e}")
            return f"（{name} 调用失败：{e}）"

        try:
            message = data["choices"][0]["message"]
        except Exception:
            print(f"[ERR] {name} 回的格式看不懂")
            return f"（{name} 回的东西看不懂：{str(data)[:300]}）"

        calls = message.get("tool_calls") or []
        if not calls:
            print(f"[AI] {name} 出答案，{len(message.get('content') or '')} 字")
            return (message.get("content") or "").strip() or f"（{name} 没回正文）"

        # 先把助手这轮的工具请求放进对话，再逐个执行、逐个回填结果
        messages.append(
            {
                "role": "assistant",
                "content": message.get("content") or "",
                "tool_calls": [
                    {
                        "id": c.get("id", ""),
                        "type": "function",
                        "function": {
                            "name": c["function"]["name"],
                            "arguments": c["function"].get("arguments") or "{}",
                        },
                    }
                    for c in calls
                ],
            }
        )
        for c in calls:
            fn = c.get("function", {})
            tool_name = fn.get("name", "")
            try:
                args = json.loads(fn.get("arguments") or "{}")
            except Exception:
                args = {}
            result = registry.call(tool_name, args)
            print(f"[TOOL] {tool_name} 返回 {len(str(result))} 字")
            messages.append(
                {"role": "tool", "tool_call_id": c.get("id", ""), "content": result}
            )

    print(f"[WARN] {name} 连着调了 {max_turns} 轮工具还没收口，停下")
    return f"（{name} 连着调了 {max_turns} 轮工具还没给答案，先停下了）"

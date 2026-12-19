"""Claude 引擎。

Anthropic 不吃 OpenAI 那套 /chat/completions，路径、鉴权头、请求体、
返回值的位置全不一样，所以单独一份，不跟那几个混：

- 路径：/v1/messages
- 鉴权：x-api-key 头 + anthropic-version 头，不是 Bearer
- 请求体：system 单独一个字段，messages 里只放 user/assistant
- 返回值：content 是数组，文字在 {"type":"text"} 里，工具请求在 {"type":"tool_use"} 里
- 工具定义：不叫 parameters，叫 input_schema

工具本体还是 API-Engines/tools 那一套，权限同样由设置页控制，
只有 OpenAI 那五家能共用的循环没法共用（协议不同），所以这里的循环自己写。
"""

import importlib.util
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

# ---------------- 可调常量：全部来自 config/params.json 的 claude 节 ----------------
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))
import conf as _conf
# ---- 以下是 config/params.json 的默认值；conf.apply 会用那里的真实内容覆盖
# 只给静态检查和「配置丢了」兜底，改数值请改 config/params.json。
BASE_URL = 'https://api.anthropic.com'
MAX_TURNS = 4
MODEL = 'claude-3-5-haiku-latest'
NAME = 'Claude'
VERSION = '2023-06-01'

_conf.apply(globals(), "claude")
print(f"[AI] {NAME} 引擎就绪，默认模型 {MODEL}")

_name = "ae_tools_registry_claude"
_spec = importlib.util.spec_from_file_location(
    _name, Path(__file__).resolve().with_name("tools") / "registry.py"
)
registry = importlib.util.module_from_spec(_spec)
sys.modules[_name] = registry
_spec.loader.exec_module(registry)


def _tools():
    """把 registry 里 OpenAI 样子的表换成 Anthropic 的样子。"""
    out = []
    for item in registry.definitions():
        fn = item["function"]
        out.append(
            {
                "name": fn["name"],
                "description": fn["description"],
                "input_schema": fn["parameters"],
            }
        )
    return out


def chat(prompt, api_key, model=None, base_url=None, timeout=60):
    """问一句（中间可以调工具），拿回最终那段文字。出错把原因当回答返回。"""
    url = (base_url or BASE_URL).rstrip("/") + "/v1/messages"
    headers = {
        "Content-Type": "application/json",
        "x-api-key": api_key,
        "anthropic-version": VERSION,
    }
    messages = [{"role": "user", "content": prompt}]
    tools = _tools()
    print(f"[AI] {NAME} 提问：{len(prompt)} 字，模型 {model or MODEL}，可用工具 {len(tools)} 个")

    for turn in range(MAX_TURNS):
        print(f"[AI] {NAME} 第 {turn + 1} 轮请求")
        body = {"model": model or MODEL, "max_tokens": 1024, "messages": messages}
        if tools:
            body["tools"] = tools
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
            print(f"[ERR] {NAME} 返回 {e.code}")
            return f"（{NAME} 返回 {e.code}：{e.read().decode('utf-8', 'replace')[:300]}）"
        except Exception as e:
            print(f"[ERR] {NAME} 调用失败：{e}")
            return f"（{NAME} 调用失败：{e}）"

        blocks = data.get("content") or []
        uses = [b for b in blocks if b.get("type") == "tool_use"]
        if not uses:
            text = "".join(b.get("text", "") for b in blocks if b.get("type") == "text")
            print(f"[AI] {NAME} 出答案，{len(text)} 字")
            return text.strip() or f"（{NAME} 没回正文）"

        # Anthropic 要求把助手这轮的原样塞回去，再一条 user 里放全部 tool_result
        messages.append({"role": "assistant", "content": blocks})
        results = []
        for use in uses:
            results.append(
                {
                    "type": "tool_result",
                    "tool_use_id": use.get("id", ""),
                    "content": registry.call(use.get("name", ""), use.get("input") or {}),
                }
            )
        messages.append({"role": "user", "content": results})

    return f"（{NAME} 连着调了 {MAX_TURNS} 轮工具还没给答案，先停下了）"


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("用法: python Claude-ai-engine.py <api_key> <提问>")
    else:
        print(chat(sys.argv[2], sys.argv[1]))

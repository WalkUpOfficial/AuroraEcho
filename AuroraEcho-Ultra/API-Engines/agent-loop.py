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
# ---- 以下是 config/params.json 的默认值；conf.apply 会用那里的真实内容覆盖
# 只给静态检查和「配置丢了」兜底，改数值请改 config/params.json。
MAX_TURNS = 10
IMAGE_MAX_WIDTH = 1280
IMAGE_QUALITY = 82

_conf.apply(globals(), "agent-loop")
print(f"[AI] 工具循环就绪，最多 {MAX_TURNS} 轮")

VISION_OK = True  # 这家服务到底收不收图片：栽过一次就记 False，后面不再白花一轮


def _image_part(path):
    """把截屏压成 JPEG data URL。原图两兆上下，原样 base64 会被接口顶回来。"""
    try:
        import base64
        import io as _io

        from PIL import Image

        img = Image.open(path).convert("RGB")
        if img.width > IMAGE_MAX_WIDTH:
            img = img.resize(
                (IMAGE_MAX_WIDTH, round(img.height * IMAGE_MAX_WIDTH / img.width)),
                Image.LANCZOS,
            )
        buf = _io.BytesIO()
        img.save(buf, "JPEG", quality=IMAGE_QUALITY)
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")
        print(f"[AI] 截屏压成 {len(b64) // 1024} KB base64")
        return "data:image/jpeg;base64," + b64
    except Exception as exc:
        print(f"[ERR] 截屏压不动：{type(exc).__name__} {exc}")
        return ""


def _is_image_msg(msg):
    """带图那条是我们自己插的：content 是列表，靠这个认。"""
    return msg.get("role") == "user" and isinstance(msg.get("content"), list)


def run(prompt, name, api_key, model, base_url, timeout=60, max_turns=MAX_TURNS):
    """问一句（中间可以调工具），拿回最终那段文字。出错把原因当回答返回。"""
    global VISION_OK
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
            body = e.read().decode("utf-8", "replace")[:300]
            if e.code in (400, 413, 415, 422) and any(_is_image_msg(m) for m in messages):
                # 这家不认图片：把图摘掉，下一轮当没这回事重问，别为一张图废掉整句话
                print(f"[AI] {name} 不收图片（{e.code}），摘掉图重来")
                VISION_OK = False
                messages[:] = [m for m in messages if not _is_image_msg(m)]
                continue
            print(f"[ERR] {name} 返回 {e.code}")
            return f"（{name} 返回 {e.code}：{body}）"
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
            shot = registry.take_image()  # 截屏工具会留一张，别的工具没有
            if shot and not VISION_OK:
                # 看不见就别装看得见：把话说明白，模型才不会编画面内容
                result = str(result) + "\n（当前模型看不到图，别描述画面，只把文件位置告诉用户。）"
                print("[AI] 这个服务不收图片，截屏只留在磁盘上")
            messages.append(
                {"role": "tool", "tool_call_id": c.get("id", ""), "content": result}
            )
            if shot and VISION_OK:
                url = _image_part(shot)
                if url:
                    messages.append(
                        {
                            "role": "user",
                            "content": [
                                {
                                    "type": "text",
                                    "text": "这是 get_screen 刚截下来的屏幕，照着画面回答，看不到就说看不到。",
                                },
                                {"type": "image_url", "image_url": {"url": url}},
                            ],
                        }
                    )
                    print("[AI] 截屏当图片附给模型")

    print(f"[WARN] {name} 连着调了 {max_turns} 轮工具还没收口，停下")
    return f"（{name} 连着调了 {max_turns} 轮工具还没给答案，先停下了）"

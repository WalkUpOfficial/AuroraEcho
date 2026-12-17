import importlib.util
import sys
import time as tm
import shutil
from pathlib import Path

import ollama
from termcolor import cprint

try:  # ollama 的异常类：新版从顶层导出，老版只在 _types 里
    from ollama import ResponseError as OllamaError
except Exception:  # pragma: no cover - 装的是老版本
    from ollama._types import ResponseError as OllamaError

OUT_PATH = Path(__file__).resolve().with_name("ai_out.txt")
ENGINES = Path(__file__).resolve().parent
ROOT = ENGINES.parent

# 工具不写在这份文件里了，全在 API-Engines/tools 下面，一个能力一个文件。
# 这里只负责把清单交给模型、把调用转给 registry，权限也由它按配置过滤。
_reg_spec = importlib.util.spec_from_file_location(
    "ae_tools_registry", ENGINES / "tools" / "registry.py"
)
registry = importlib.util.module_from_spec(_reg_spec)
_reg_spec.loader.exec_module(registry)

CFG = registry.load_cfg()
MODEL = CFG.get("model") or "qwen3:8b"
print(f"[AI] local engine up, model {MODEL}")

messages = {}
# keep_alive=-1：模型一直留在显存里，别问完一句就放掉。
# 放掉的代价是下一句又要花几秒到十几秒重新装进去——那才是"等好久"的来源。
# 真正卸下由 AuroraEcho 退出时统一发 keep_alive=0 完成。
ollama.generate(model=MODEL, prompt="你好！请说中文！", keep_alive=-1)   # 预热

# ---------------- 可调常量：全部来自 config/params.json 的 ollama 节 ----------------
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # 从别处启动也能找到 conf.py
import conf as _conf
_conf.apply(globals(), "ollama")

# 推理深度六档：每问一句现读一次配置，设置里改了不用重启引擎。
# 第一个值是追加给模型的提示，第二个值是 ollama 的 think 开关。
# 极低直接把 think 关掉——思考链一关，首字出来最快。
# 情感那档不是"想得更多"，是"说得更像人"：先接住情绪，再用口语往下讲。


# 这个模型到底吃不吃 think。第一次被 400 打回来就记成 False，之后不再试。
CAN_THINK = True


def model_can_think(model):
    """问 ollama 一句：这模型有没有 thinking 能力。问不到就先当它能，交给 400 兜底。"""
    try:
        info = ollama.show(model)
        caps = None
        if isinstance(info, dict):
            caps = info.get("capabilities")
        else:
            caps = getattr(info, "capabilities", None)
        if caps is None:
            print("[AI] model capabilities unknown, assuming thinking is allowed")
            return True
        allowed = "thinking" in [str(c).strip().lower() for c in caps]
        print(f"[AI] model capabilities {list(caps)}, thinking {allowed}")
        return allowed
    except Exception as exc:
        print(f"[AI] cannot probe capabilities, assuming thinking is allowed: {type(exc).__name__} {exc}")
        return True


def think_setting():
    """返回（系统提示, 是否思考）。配置缺项就当普通。"""
    try:
        raw = str(registry.load_cfg().get("thinking level") or "普通").strip()
    except Exception:
        raw = "普通"
    style, do_think = THINK_STYLE.get(raw, ("", True))
    level = LEVEL_NAME.get(raw, raw)
    print(f"[AI] thinking level {level}, think={do_think}")
    return (SYSTEM + ("\n" + style if style else "")), do_think

def w(ch):
    return 2 if ord(ch) > 127 else 1      # 中文占两列


def clear_lines(lines):
    print('\r\033[2K', end="", flush=True)
    for _ in range(lines - 1):
        print('\033[1A\r\033[2K', end="", flush=True)



def _raw_stream(msgs, flag):
    """真去要一段流。think 开关按参数给，别的都一样。"""
    return ollama.chat(
        model=MODEL,
        messages=msgs,
        tools=registry.definitions(),  # 每轮重新取，设置里刚改的权限立刻生效
        stream=True,
        think=flag,
        keep_alive=-1,  # 同上：常驻，退出时才释放
        options={"num_ctx": int(CFG.get("token limit") or 8192), "num_predict": -1},
    )


OPEN_TAG = "<think>"
CLOSE_TAG = "</think>"


def _hold(text, start, tag):
    """尾巴上可能是个没拼完的标签：先扣住，等下一块再判断。"""
    for cut in range(min(len(tag) - 1, len(text) - start), 0, -1):
        if text.endswith(tag[:cut]):
            return cut
    return 0


def strip_think(chunks):
    """有些模型没 thinking 能力，却照样在正文里吐 <think> 标签。

    能配对的整段丢掉（那是它的内心独白，不该当答案念出来），
    配不上就只把标签本身抹掉。标签可能被拆在两块里，所以尾巴要扣一点。
    """
    buf = ""
    inside = False
    for chunk in chunks:
        msg = chunk.message
        text = buf + (getattr(msg, "content", None) or "")
        buf = ""
        out = []
        pos = 0
        while pos < len(text):
            if inside:
                at = text.find(CLOSE_TAG, pos)
                if at < 0:
                    buf = text[len(text) - _hold(text, pos, CLOSE_TAG):]
                    pos = len(text)
                else:
                    pos = at + len(CLOSE_TAG)
                    inside = False
            else:
                at = text.find(OPEN_TAG, pos)
                if at < 0:
                    cut = _hold(text, pos, OPEN_TAG)
                    out.append(text[pos : len(text) - cut] if cut else text[pos:])
                    buf = text[len(text) - cut :] if cut else ""
                    pos = len(text)
                else:
                    out.append(text[pos:at])
                    pos = at + len(OPEN_TAG)
                    inside = True
        try:
            msg.content = "".join(out)
        except Exception:
            pass
        yield chunk


def stream_chat(msgs, want_think):
    """吐一轮对话的流；这模型不吃 think 就自动去掉 think 再来一次。

    heretic 这类改过的模型没有 thinking 能力，带 think=True 直接 400。
    不能因为这个把整句问话丢掉——退回不思考，答案照样给。
    退回之后正文里常带着 <think> 标签，顺手剥掉再往上送。
    """
    global CAN_THINK
    flag = bool(want_think and CAN_THINK)
    try:
        stream = _raw_stream(msgs, flag)
        if flag:
            yield from stream
        else:
            yield from strip_think(stream)
    except OllamaError as exc:
        text = str(exc)
        if not flag or "does not support thinking" not in text:
            print(f"[AI] local engine error: {type(exc).__name__} {text}")
            raise
        CAN_THINK = False
        print("[AI] model has no thinking capability, retrying without think")
        yield from strip_think(_raw_stream(msgs, False))


def save(problem, answer, calls):
    """把这一轮的问、工具调用、工具拿回来的结果、答，追加进 ai_out.txt。"""
    stamp = tm.strftime("%Y-%m-%d %H:%M:%S")
    lines = [f"===== {stamp} =====", f"Q: {problem}"]
    for name, arg, data in calls:
        lines.append(f"[工具] {name} {arg}")
        text = " ".join(str(data).split())  # 折成一行的同时压掉多余空白
        if len(text) > RESULT_LIMIT:
            text = text[:RESULT_LIMIT] + "…"
        lines.append(f"[结果] {text}")
    lines += [f"A: {answer}", ""]
    with OUT_PATH.open("a", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


CAN_THINK = model_can_think(MODEL)  # 起来先问一句：这模型会不会思考


while True:
    try:
        problem = input('Please Enter the problem:')
    except (EOFError, KeyboardInterrupt):
        break
    if problem.strip() == "exit":
        break

    system_text, do_think = think_setting()  # 档位每句现读，改了立刻算数
    print(f"[AI] got question, {len(problem)} chars")

    key, n = problem, 2
    while key in messages:
        key = f"{problem} ({n})"
        n += 1

    msgs = [{"role": "system", "content": (system_text + "\n" + registry.system_hint())}]
    for k, v in messages.items():
        msgs.append({"role": "user", "content": k})
        msgs.append({"role": "assistant", "content": v})
    msgs.append({"role": "user", "content": problem})

    answer = ""
    calls = []
    for turn in range(3):
        content_parts = []
        tool_calls = []
        started = False
        answered = False
        cols = shutil.get_terminal_size().columns
        lines, line_w = 1, 0

        label = "thinking..." if turn == 0 else "fetching data..."
        print(f"[AI] round {turn + 1}, {label}")
        for i in label:
            cprint(i, color="dark_grey", end="", flush=True)
            tm.sleep(0.1)
        print('\r', end="")

        for chunk in stream_chat(msgs, do_think):
            m = chunk.message

            if not started:
                print('\r\033[K', end="", flush=True)
                started = True

            t = getattr(m, "thinking", None)
            if t and not answered:
                for ch in t.replace('\n', ''):
                    cprint(ch, color="dark_grey", end="", flush=True)
                    tm.sleep(0.02)

                    line_w += w(ch)
                    if line_w > cols:
                        lines += 1
                        line_w = w(ch)

                    if ch == '。':
                        tm.sleep(0.65)
                        clear_lines(lines)
                        lines, line_w = 1, 0

            c = getattr(m, "content", None)
            if c:
                if not answered:
                    clear_lines(lines)
                    lines, line_w = 1, 0

                    for i in "thought done":
                        cprint(i, color="dark_grey", end="", flush=True)
                        tm.sleep(0.1)
                    print('\r', end="")
                    tm.sleep(1)
                    answered = True

                for ch in c:
                    print(ch, end="", flush=True)
                    tm.sleep(0.001)
                content_parts.append(c)

            if getattr(m, "tool_calls", None):
                tool_calls = m.tool_calls

        if not answered:
            clear_lines(lines)

        answer = "".join(content_parts)

        if tool_calls:
            msgs.append({
                "role": "assistant",
                "content": answer or "",
                "tool_calls": [
                    {"function": {"name": tc.function.name,
                                  "arguments": tc.function.arguments}}
                    for tc in tool_calls
                ],
            })
            for tc in tool_calls:
                name = tc.function.name
                args = tc.function.arguments or {}

                # 参数只用来打一行日志，真正干活交给 registry，工具自己校验
                arg = next((str(v) for v in args.values() if v not in ("", None)), "")
                cprint(f"[{name}] {arg}", color="dark_grey")
                data = registry.call(name, args)

                calls.append((name, arg, data))
                msgs.append({"role": "tool", "content": data, "tool_name": name})
            print()
            continue

        break

    print()
    if not answer:
        answer = "(tool calls hit the limit, no answer produced)"

    save(problem, answer, calls)
    print(f"[AI] answer {len(answer)} chars, {len(calls)} tool calls, written to ai_out.txt")
    cprint(f"[wrote] {OUT_PATH}", color="dark_grey")

    messages[key] = answer
    if len(messages) > 10:
        messages.pop(next(iter(messages)))

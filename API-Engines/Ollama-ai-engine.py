import importlib.util
import sys
import time as tm
import shutil
from pathlib import Path

import ollama
from termcolor import cprint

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

messages = {}
ollama.generate(model=MODEL, prompt="你好！请说中文！")      # 预热

SYSTEM = (
    "你是一个可以直接访问本机的助手。\n"
    "回答前必须先完整推理：分析问题、列出关键点、检查有没有遗漏，"
    "确认无误后再给出结论。不允许跳过推理直接回答。"
)

def w(ch):
    return 2 if ord(ch) > 127 else 1      # 中文占两列

def clear_lines(lines):
    print('\r\033[2K', end="", flush=True)
    for _ in range(lines - 1):
        print('\033[1A\r\033[2K', end="", flush=True)

RESULT_LIMIT = 300  # 每个工具结果最多写多少字符进文件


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


while True:
    try:
        problem = input('Please Enter the problem:')
    except (EOFError, KeyboardInterrupt):
        break
    if problem.strip() == "exit":
        break

    key, n = problem, 2
    while key in messages:
        key = f"{problem} ({n})"
        n += 1

    msgs = [{"role": "system", "content": (SYSTEM + "\n" + registry.system_hint())}]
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

        label = "思考中..." if turn == 0 else "拉取数据中..."
        for i in label:
            cprint(i, color="dark_grey", end="", flush=True)
            tm.sleep(0.1)
        print('\r', end="")

        for chunk in ollama.chat(
            model=MODEL,
            messages=msgs,
            tools=registry.definitions(),  # 每轮重新取，设置里刚改的权限立刻生效
            stream=True,
            think=True,
            options={"num_ctx": int(CFG.get("token limit") or 8192), "num_predict": -1},
        ):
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

                    for i in "思考完毕":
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
        answer = "（工具调用次数超限，未能给出回答）"

    save(problem, answer, calls)
    cprint(f"[写入] {OUT_PATH}", color="dark_grey")

    messages[key] = answer
    if len(messages) > 10:
        messages.pop(next(iter(messages)))

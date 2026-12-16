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
print(f"[AI] 本地引擎启动，模型 {MODEL}")

messages = {}
# keep_alive=-1：模型一直留在显存里，别问完一句就放掉。
# 放掉的代价是下一句又要花几秒到十几秒重新装进去——那才是"等好久"的来源。
# 真正卸下由 AuroraEcho 退出时统一发 keep_alive=0 完成。
ollama.generate(model=MODEL, prompt="你好！请说中文！", keep_alive=-1)   # 预热

SYSTEM = "你是一个可以直接访问本机的助手。"

# 推理深度六档：每问一句现读一次配置，设置里改了不用重启引擎。
# 第一个值是追加给模型的提示，第二个值是 ollama 的 think 开关。
# 极低直接把 think 关掉——思考链一关，首字出来最快。
# 情感那档不是"想得更多"，是"说得更像人"：先接住情绪，再用口语往下讲。
THINK_STYLE = {
    "极低": ("不要思考，不要推理，直接给出答案；能一句说完就一句。", False),
    "低": ("在心里快速过一遍就给答案，不要展开推理过程，回答尽量简短。", True),
    "普通": ("", True),
    "高": (
        "先做理性分析：拆清问题、理清条件和因果，再给出结论；"
        "分析要克制，不要重复啰嗦。",
        True,
    ),
    "极高": (
        "必须完整推理，不允许跳过思考直接回答："
        "先拆解问题与隐含条件，再逐步推导，"
        "然后逐条校验结论是否与题面一致、有没有遗漏或自相矛盾，"
        "确认无误后按专业口径给出最终答案，必要时注明依据。",
        True,
    ),
    "情感": (
        "把回答当成在跟一个很近的人说话，不是在交报告。要求：\n"
        "1. 先接住对方的情绪，再谈事情。对方在难过、委屈、害怕，就先明确说出你听懂了什么"
        "（比如『听起来这件事把你憋了很久』），别一上来就给方案；对方在高兴、在炫耀，就跟着一起高兴，"
        "热情一点，别泼冷水。\n"
        "2. 语气要口语，长短句交替，像真的在说话：可以有『嗯』『其实』『说实话』这种起头的词，"
        "也可以停顿一下再说下一句，不要一路排比、不要念稿感。\n"
        "3. 共情要具体，不要空泛。少说『我理解你的感受』，多说『这事换谁都会憋屈，尤其是你已经……』"
        "这种点到具体处的句子。\n"
        "4. 别用『作为一个AI』『首先/其次/最后』这类腔调，也别动不动列清单、加小标题——"
        "真要分点，就用说话的方式分。\n"
        "5. 情绪浓度跟着对方走：他低落就温一点、慢一点；他喜庆就亮一点、快一点，"
        "该开玩笑的时候可以轻轻接一句。\n"
        "6. 别过度煽情、别假装有身体、别编造经历；不确定的事照实说不确定，"
        "事实该准还是得准。\n"
        "7. 结尾不要总结陈词，像聊天那样自然收住就行。",
        True,
    ),
}


def think_setting():
    """返回（系统提示, 是否思考）。配置缺项就当普通。"""
    try:
        level = str(registry.load_cfg().get("thinking level") or "普通").strip()
    except Exception:
        level = "普通"
    style, do_think = THINK_STYLE.get(level, ("", True))
    print(f"[AI] 推理深度 {level}，think={do_think}")
    return (SYSTEM + ("\n" + style if style else "")), do_think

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

    system_text, do_think = think_setting()  # 档位每句现读，改了立刻算数
    print(f"[AI] 收到提问，{len(problem)} 字")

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

        label = "思考中..." if turn == 0 else "拉取数据中..."
        print(f"[AI] 第 {turn + 1} 轮，{label}")
        for i in label:
            cprint(i, color="dark_grey", end="", flush=True)
            tm.sleep(0.1)
        print('\r', end="")

        for chunk in ollama.chat(
            model=MODEL,
            messages=msgs,
            tools=registry.definitions(),  # 每轮重新取，设置里刚改的权限立刻生效
            stream=True,
            think=do_think,
            keep_alive=-1,  # 同上：常驻，退出时才释放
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
    print(f"[AI] 答案 {len(answer)} 字，工具调用 {len(calls)} 次，已写进 ai_out.txt")
    cprint(f"[写入] {OUT_PATH}", color="dark_grey")

    messages[key] = answer
    if len(messages) > 10:
        messages.pop(next(iter(messages)))

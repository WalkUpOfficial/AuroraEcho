"""把一句话交出去，拿回一段回答。

分发规则跟设置里的「AI 引擎」一致：
  Ollama（离线）  起一个引擎进程，把话喂进它的 REPL，答案从 ai_out.txt 里捞
  其余五家        那边的引擎本来就是一次问一次答的小程序，直接当命令行调用
  不认识的         退回 Ollama，宁可慢一点也别没反应
"""

import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

ENGINES = Path(__file__).resolve().parents[1]  # API-Engines
ROOT = ENGINES.parent
CONFIG = ROOT / "config" / "startup" / "AuroraEcho.json"
OUT_PATH = ENGINES / "ai_out.txt"

PYTHON = Path(sys.executable)
PYTHONW = PYTHON.with_name("pythonw.exe")  # 有就用它，免得闪黑框
EXE = str(PYTHONW if PYTHONW.exists() else PYTHON)

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
# ---------------- 可调常量：全部来自 config/params.json 的 ask 节 ----------------
import sys as _sys
_sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # 从别处启动也能找到 conf.py
import conf as _conf
# ---- 以下是 config/params.json 的默认值；conf.apply 会用那里的真实内容覆盖
# 只给静态检查和「配置丢了」兜底，改数值请改 config/params.json。
OLLAMA_TIMEOUT = 180
POLL = 0.25

_conf.apply(globals(), "ask")


def load_cfg():
    try:
        return json.loads(CONFIG.read_text(encoding="utf-8"))
    except Exception:
        return {}


def engine_file(provider):
    """服务商 → 引擎文件名。没在表里的按 Ollama 走。"""
    table = {
        "OpenAI": "OpenAI-ai-engine.py",
        "Claude": "Claude-ai-engine.py",
        "Qwen": "Qwen-ai-engine.py",
        "Kimi": "Kimi-ai-engine.py",
        "DeepSeek": "DeepSeek-ai-engine.py",
        "豆包": "Doubao-ai-engine.py",
    }
    return table.get(provider, "Ollama-ai-engine.py")


def ask(text):
    """同步调用：说一句，等一段回答。调用方自己丢线程里跑。"""
    text = (text or "").strip()
    _CANCEL.clear()  # 新的一句开始，把上一句的"停止"旗子收掉
    if not text or _STOP.is_set():
        print("[ASK] 空话或正在退出，直接返回")
        return ""
    cfg = load_cfg()
    provider = cfg.get("ai provider") or "Ollama（离线）"
    script = ENGINES / engine_file(provider)
    print(f"[ASK] 交给 {provider}，{len(text)} 字")

    if not script.exists():
        print(f"[ERR] 找不到引擎文件 {script.name}")
        return f"（找不到 {script.name}）"
    if provider.startswith("Ollama"):
        return _ask_ollama(script, text)
    answer = _ask_api(script, text, cfg)
    if _CANCEL.is_set():
        print("[ASK] 这一句被停止（API 线），扔掉")
        return ""
    return answer


# ---------------- 本地：走 REPL ----------------
# 这个 REPL 只开一次，之后每句都复用同一个进程——问完不杀、也不重开。
# 以前是一句一个进程：每次启动都要重新 import ollama、再跑一遍预热，
# 光这些就十几秒；而模型本身（keep_alive=-1）其实一直躺在显存里，
# 被杀掉的只是那个壳。现在进程留着，第二句起只剩推理本身的时间。
_PROC = None
_PROC_SCRIPT = None
_LOCK = threading.Lock()
_STOP = threading.Event()  # 程序要退了：让正在等答案的那句立刻收手，而不是拖到超时
_CANCEL = threading.Event()  # 用户按了"停止"：这一句作废，但引擎还留着下次用


def cancel():
    """打断眼下这一句：等答案的循环立刻收手，顺手把 REPL 掐掉。

    和 close() 的区别：这个不立 _STOP 旗子，也不关模型，
    下一句提问会自动重开一个 REPL——只是把这次白跑的计算扔掉。
    """
    print("[ASK] 收到停止请求")
    _CANCEL.set()
    if _LOCK.acquire(timeout=0.5):
        try:
            _stop_repl()  # 壳一死，等 ai_out.txt 的那个循环马上就能看到
        finally:
            _LOCK.release()
    else:
        _stop_repl()  # 拿不到锁说明正卡在写 stdin，直接掐更利索


def _repl(script):
    """拿一个还在跑的 REPL：还活着就复用，死了或换了引擎文件才重开。"""
    global _PROC, _PROC_SCRIPT

    if _STOP.is_set():
        return None  # 已经在退了，别再新开一个进程
    if _PROC is not None and _PROC.poll() is None and _PROC_SCRIPT == str(script):
        return _PROC

    print(f"[ASK] 起一个本地引擎进程 pid 待定：{script.name}")
    _stop_repl()
    env = dict(os.environ)  # 环境变量里可能已经有 PYTHONIOENCODING，先拷贝再覆盖
    env["PYTHONIOENCODING"] = "utf-8"
    _PROC = subprocess.Popen(
        [EXE, str(script)],
        cwd=str(ENGINES),
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,  # 它自己把问和答都写进 ai_out.txt，控制台不用看
        stderr=subprocess.DEVNULL,
        env=env,
        creationflags=NO_WINDOW,
    )
    _PROC_SCRIPT = str(script)
    print(f"[ASK] 本地引擎已起，pid {_PROC.pid}")
    return _PROC


def _stop_repl():
    """把那个常驻的 REPL 收掉：先客气地送一行 exit，不走就掐。"""
    global _PROC, _PROC_SCRIPT

    proc, _PROC, _PROC_SCRIPT = _PROC, None, None
    if proc is None:
        return
    print(f"[ASK] 收掉本地引擎 pid {proc.pid}")
    try:
        if proc.poll() is None:
            proc.stdin.write(b"exit\n")
            proc.stdin.flush()
            proc.wait(1.5)
    except Exception:
        pass
    try:
        if proc.poll() is None:
            proc.kill()
    except Exception:
        pass


def close():
    """退出时调用：先立"要退"的旗子，再关 REPL 外壳。

    旗子第一：正在等答案的那句会在下一个 0.25 秒的圈里看到它，
    直接返回而不是干等到 180 秒超时——不然关个程序还得等模型把话说完。
    模型本身不在这儿卸——AuroraEcho 退出时统一 keep_alive=0，中途一句都不放。
    """
    _STOP.set()
    print("[ASK] 收到退出信号，收手")
    if _LOCK.acquire(timeout=2.0):  # 等那一句自己收手，最多两秒
        try:
            _stop_repl()
        finally:
            _LOCK.release()


def _ask_ollama(script, text):
    """喂给 REPL，然后盯着 ai_out.txt 等它写出这一轮的答案。

    不去改 REPL 的 while True（那是它该有的样子），所以只能这样对接：
    写一行、等文件里多出一个新的 ===== 块，再把这一段切出来。
    """
    with _LOCK:
        if _STOP.is_set():
            return ""
        start = OUT_PATH.stat().st_size if OUT_PATH.exists() else 0
        print(f"[ASK] 写进本地引擎，从输出第 {start} 字节往后等")
        proc = _repl(script)
        if proc is None:
            return ""
        try:
            proc.stdin.write((text + "\n").encode("utf-8"))
            proc.stdin.flush()
            deadline = time.time() + OLLAMA_TIMEOUT
            while time.time() < deadline:
                if _STOP.is_set():
                    return ""  # 正在退出：别让关窗口卡在等回答上
                if _CANCEL.is_set():
                    print("[ASK] 这一句被停止，扔掉")
                    return ""  # 用户按了停止：这句作废，别把半截答案贴到界面上
                time.sleep(POLL)
                if OUT_PATH.exists() and OUT_PATH.stat().st_size > start:
                    with OUT_PATH.open("r", encoding="utf-8") as f:
                        f.seek(start)
                        chunk = f.read()
                    answer = _pull_answer(chunk)
                    if answer:
                        print(f"[ASK] 本地答案到手，{len(answer)} 字")
                        return answer
                if proc.poll() is not None:
                    print("[WARN] 本地引擎自己退了")
                    _stop_repl()  # 它自己退了（崩了 / 被杀），下次重开一个
                    return "（本地引擎退出了，下次提问会重新连）"
            print("[WARN] 本地模型超时没回话")
            return "（本地模型超时没回话）"
        except Exception as exc:
            print(f"[ERR] 本地引擎出错：{exc}")
            _stop_repl()
            return f"（本地引擎出错：{exc}）"


def _pull_answer(chunk):
    """从新追加的那段文本里切出 A: 后面的话；还没写完就返回空串。"""
    if "=====" not in chunk or "\nA: " not in chunk:
        return ""
    body = chunk.split("\nA: ", 1)[1]
    lines = []
    for line in body.splitlines():
        if line.startswith("====="):  # 下一轮已经开始了
            break
        lines.append(line)
    answer = "\n".join(lines).strip()
    return answer if answer else ""

def _ask_api(script, text, cfg):
    key = cfg.get("api key") or ""
    if not key:
        print(f"[WARN] {cfg.get('ai provider')} 没填 API Key")
        return f"（{cfg.get('ai provider')} 还没填 API Key）"
    print(f"[ASK] 调云端引擎 {script.name}")
    try:
        done = subprocess.run(
            [EXE, str(script), key, text],
            cwd=str(ENGINES),
            capture_output=True,
            timeout=int(cfg.get("timeout") or 60),
            creationflags=NO_WINDOW,
        )
    except subprocess.TimeoutExpired:
        print("[WARN] 云端接口超时")
        return "（云端接口超时）"
    except Exception as exc:
        print(f"[ERR] 云端调用失败：{exc}")
        return f"（调用失败：{exc}）"
    out = done.stdout.decode("utf-8", "replace").strip()
    print(f"[ASK] 云端回来了，退出码 {done.returncode}，{len(out)} 字")
    return out or f"（没有输出，退出码 {done.returncode}）"


if __name__ == "__main__":
    try:
        print(ask(" ".join(sys.argv[1:]) or "你好"))
    finally:
        close()  # 手动跑一次也别把 REPL 留在后台

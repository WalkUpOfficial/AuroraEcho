"""日志：每一行都排成同一个样子，排查的时候一眼能扫。

格式固定为：
    [21:22:41.231] [VOICE]/正在解压语音模型 12%

时间在最前（方括号 + 冒号分隔），接着是类型（主类，大写），一个斜杠，
斜杠后面是当前在做的事（中文）。

装法分两种，但格式化一直都在：
  - 普通运行：只把控制台的字排成这个格式，不落盘；
  - 设置 → 高级操作里打开「调试日志」：同样的字再抄一份进 logs/，按天切、留 7 天。

类型不用每处手写：代码里照旧 print("[语音] xxx")，这里按 _TAG_KIND 换成 VOICE；
也可以直接 print("[LOAD] xxx") 或用 say("LOAD", "xxx") 精确指定。
"""

import io
import json
import re
import sys
import threading
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]  # API-Engines -> 仓库根
LOG_DIR = ROOT / "logs"
CONFIG_PATH = ROOT / "config" / "startup" / "AuroraEcho.json"
KEEP_DAYS = 7

_lock = threading.Lock()
_fh = None
_installed = False
_orig_out = None
_orig_err = None

# 中文标签 → 类型。类型一律大写英文：短、对齐、扫一眼就知道是哪一块。
_TAG_KIND = {
    "配置": "CONFIG",
    "参数": "CONFIG",
    "设置": "SETTINGS",
    "唤出": "WAKE",
    "唤醒": "WAKE",
    "自启": "STARTUP",
    "日志": "LOG",
    "朗读": "TTS",
    "线程": "THREAD",
    "音效": "SOUND",
    "快捷键": "KEY",
    "语音": "VOICE",
    "听到": "VOICE",
    "状态": "STATE",
    "预热": "MODEL",
    "预热失败": "MODEL",
    "释放": "MODEL",
    "释放失败": "MODEL",
    "托盘": "TRAY",
    "操控": "TOOL",
    "工具": "TOOL",
    "引擎": "AI",
    "常驻": "APP",
    "清理": "CLEAN",
    "加载": "LOAD",
    "界面": "UI",
    "窗口": "UI",
    "主题": "THEME",
    "错误": "ERR",
}

_ASCII_KIND = re.compile(r"^[A-Z][A-Z0-9_]{0,11}$")
_TAG = re.compile(r"^\[([^\[\]]{1,16})\]\s*(.*)$")
_BAD = re.compile(r"失败|错误|异常|Error|Traceback|拒绝|无效")
_LINE = re.compile(r"^\[\d{2}:\d{2}:\d{2}\.\d{3}\] \[")


def kind_task(line):
    """把一行拆成（类型, 事情）。已经是新格式的行原样放回去。"""
    text = str(line).rstrip("\r")
    if not text.strip():
        return None, ""
    if _LINE.match(text):
        return None, text  # 已经排好了，别再套一层
    match = _TAG.match(text)
    if match:
        tag, rest = match.group(1).strip(), match.group(2).strip()
        if _ASCII_KIND.match(tag):
            return tag, rest
        kind = _TAG_KIND.get(tag)
        if kind:
            return kind, rest
        return "INFO", text  # 不认识的标签：整行保留，类型归 INFO
    return ("ERR" if _BAD.search(text) else "INFO"), text


def format_line(line):
    """排成 [时间] [类型]/事情。空行原样返回空串。"""
    kind, task = kind_task(line)
    if kind is None:
        return task
    stamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]
    return f"[{stamp}] [{kind}]/{task}" if task else f"[{stamp}] [{kind}]"


def say(kind, task):
    """直接指定类型打一行，比 print("[标签] …") 更明确。"""
    print(f"[{str(kind).upper()}] {task}")


class _Null(io.TextIOBase):
    """pythonw 下没有控制台，sys.stdout 是 None；给它个哑对象，print 不至于炸。"""

    encoding = "utf-8"

    def write(self, text):
        return len(text) if text else 0

    def flush(self):
        return None


class _Tee(io.TextIOBase):
    """控制台一份、（开了调试日志时）文件再一份。

    两边都写排好格式的行——所以控制台的字和日志文件永远长得一样。
    按行攒：没换行就先憋着，攒到一行再统一排格式。
    """

    encoding = "utf-8"

    def __init__(self, original, fh=None):
        self._orig = original or _Null()
        self._fh = fh
        self._buf = ""

    def write(self, text):
        if isinstance(text, bytes):
            text = text.decode("utf-8", "replace")
        if not text:
            return 0
        with _lock:
            self._buf += text
            while "\n" in self._buf:
                line, self._buf = self._buf.split("\n", 1)
                self._emit(line)
        return len(text)

    def _emit(self, line):
        out = format_line(line)
        if out:
            try:
                self._orig.write(out + "\n")
                self._orig.flush()
            except Exception:
                pass
            if self._fh is not None:
                try:
                    self._fh.write(out + "\n")
                    self._fh.flush()
                except Exception:
                    pass

    def flush(self):
        try:
            self._orig.flush()
        except Exception:
            pass
        with _lock:
            if self._buf.strip():
                self._emit(self._buf)
            self._buf = ""
        if self._fh is not None:
            try:
                self._fh.flush()
            except Exception:
                pass

    def writable(self):
        return True

    def isatty(self):
        return False

    def set_file(self, fh):
        """开关拨动时就地换落盘目标：格式化一直在，只是收不收那份抄本。"""
        with _lock:
            self._fh = fh


def _rotate(name):
    """只留最近 7 天的日志，同一天的接着往后写。"""
    limit = datetime.now() - timedelta(days=KEEP_DAYS)
    for old in LOG_DIR.glob(f"{name}-*.log"):
        try:
            day = datetime.strptime(old.stem.split("-", 1)[1], "%Y-%m-%d")
        except ValueError:
            continue
        if day < limit:
            try:
                old.unlink()
            except OSError:
                pass


def enabled():
    """配置里「debug log」开没开。文件丢了、读坏了，一律当没开。"""
    try:
        cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except Exception:
        return False
    return bool(cfg.get("debug log", False))


def setup(name="AuroraEcho", force=None):
    """装好输出管道：控制台永远排格式，开没开调试日志只决定要不要落盘。

    force=True 时无视配置直接写文件（测试用）。返回日志文件路径，没落盘返回空串。
    已经装过再调用，只在「本来没落盘、现在要落盘」时补开文件，不会把管道套两层。
    """
    global _fh, _installed, _orig_out, _orig_err
    want_file = enabled() if force is None else force
    if _installed:
        if want_file and _fh is None:
            _fh = _open_file(name)
            for stream in (sys.stdout, sys.stderr):
                if isinstance(stream, _Tee):
                    stream.set_file(_fh)
            if _fh is not None:
                print(f"[LOG] 已开始落盘 {_fh.name}")
        return _fh.name if _fh is not None else ""

    if want_file:
        _fh = _open_file(name)

    _orig_out, _orig_err = sys.stdout, sys.stderr
    sys.stdout = _Tee(sys.stdout, _fh)
    sys.stderr = _Tee(sys.stderr, _fh)
    _installed = True
    if _fh is not None:
        print(f"[LOG] 写入 {_fh.name}")
        return str(_fh.name)
    print("[LOG] 调试日志关着，只排在控制台")
    return ""


def _open_file(name):
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        _rotate(name)
        path = LOG_DIR / f"{name}-{datetime.now():%Y-%m-%d}.log"
        return path.open("a", encoding="utf-8", buffering=1)
    except Exception as exc:  # 日志本身不该拦住程序启动
        print("[LOG] 打不开日志文件：", exc)
        return None


def stop():
    """关掉落盘（控制台的格式照旧）——设置里把开关拨回去时就地生效。"""
    global _fh
    with _lock:
        fh, _fh = _fh, None
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, _Tee):
            stream.set_file(None)
    try:
        if fh is not None:
            fh.close()
    except Exception:
        pass
    print("[LOG] 已停用落盘，只排在控制台")


def latest_log():
    """logs/ 里最近写过的那个文件；一个都没有就返回 None。"""
    try:
        files = [p for p in LOG_DIR.glob("*.log") if p.is_file()]
    except OSError:
        return None
    if not files:
        return None
    return max(files, key=lambda p: p.stat().st_mtime)


def tail(path, limit=400):
    """读日志的尾巴：日志一直在长，取最后 limit 行就够看现场了。"""
    try:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
    except Exception:
        return []
    lines = text.splitlines()
    return lines[-limit:] if limit and len(lines) > limit else lines


def log_path(name="AuroraEcho"):
    """当天日志的路径，没有就返回空串。"""
    return str(LOG_DIR / f"{name}-{datetime.now():%Y-%m-%d}.log") if LOG_DIR.exists() else ""
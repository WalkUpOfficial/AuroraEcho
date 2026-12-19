"""日志：每一行都排成同一个样子，排查的时候一眼能扫。

格式仿 Minecraft，固定为：
    [21:22:41] [Load/ING] 正在加载模型
    [21:22:41] [Reader/Files] Reading model files.

从左到右三段，缺一不可：
  1. 时间——方括号列表形式，时分秒三节，冒号隔开，不带毫秒；
  2. 第二个方括号里分两格，一个斜杠隔开，两个词都抬头大写：
     前半是「哪一块在动」——Load / Voice / Tool / Think / Window…
     后半是「这件事的形态」——ing、ed 这类整词大写（ING / ED），
     普通名词只把头一个字大写（Files / Model）。正在做写 ING，
     做完了写 ED（话里出现 完成/已/就绪/成功… 就自动算做完）。
  3. 一句人话，接在后面。

想自己定那一格就写 print("[Reader/Files] Reading model files.")，
斜杠两边原样给你抬头；不想管就照旧 print("[加载] 正在加载模型")，
这里按 _TAG_KIND 认模块、按话里的字判 ING / ED。

装法分两种，但格式化一直都在：
  - 普通运行：只把控制台的字排成这个格式，不落盘；
  - 设置 → 高级操作里打开「调试日志」：同样的字再抄一份进 logs/，按天切、留 7 天。

最后那句人话的中英切换交给 i18n（日志语言，跟界面语言各管各的）：
日志里写中文，落盘前按 assets/languages 里的表换。换不出来就留着中文——
总比把一句话丢了强。
"""

import io
import json
import re
import sys
import threading
import time
import traceback
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]  # API-Engines -> 仓库根
LOG_DIR = ROOT / "logs"
CONFIG_PATH = ROOT / "config" / "startup" / "AuroraEcho.json"
# ---------------- 可调常量：全部来自 config/params.json 的 logbook 节 ----------------
import sys as _sys
_sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # 从别处启动也能找到 conf.py
import conf as _conf
# ---- 以下是 config/params.json 的默认值；conf.apply 会用那里的真实内容覆盖
# 只给静态检查和「配置丢了」兜底，改数值请改 config/params.json。
KEEP_DAYS = 7
LINE_GAP = 0.02

_conf.apply(globals(), "logbook")

# 日志语言：和界面语言共用一份语言包，规则在 i18n 里
try:
    _here = str(Path(__file__).resolve().parent)
    if _here not in sys.path:
        sys.path.insert(0, _here)
    import i18n as _i18n
except Exception:  # 语言包坏了也不该让日志装不上
    _i18n = None


def _tr(text):
    """日志任务那半句按配置换语言；换不了就原样。"""
    if _i18n is None or not text:
        return text
    try:
        return _i18n.log_text(text)
    except Exception:
        return text

# 必须是可重入锁：排格式时会去查翻译，翻译层发现漏翻又要打一行告警，
# 那行告警还是会回到 write()。普通 Lock 会在同一个线程里自己把自己锁死——
# 症状就是日志停在某一行，界面再也起不来。
_lock = threading.RLock()
_fh = None
_installed = False
_orig_out = None
_orig_err = None
_name = "AuroraEcho"

# 中文标签 → 类型。类型一律大写英文：短、对齐、扫一眼就知道是哪一块。
_TAG_KIND = {
    "配置": "CONFIG",
    "参数": "CONFIG",
    "设置": "SETTINGS",
    "设置窗": "SETTINGS",
    "唤出": "WAKE",
    "唤醒": "WAKE",
    "输入": "INPUT",
    "打字": "INPUT",
    "自启": "STARTUP",
    "启动": "BOOT",
    "日志": "LOG",
    "朗读": "TTS",
    "线程": "THREAD",
    "音效": "SOUND",
    "快捷键": "KEY",
    "按键": "KEY",
    "语音": "VOICE",
    "听到": "VOICE",
    "麦克风": "VOICE",
    "状态": "STATE",
    "预热": "MODEL",
    "预热失败": "MODEL",
    "释放": "MODEL",
    "释放失败": "MODEL",
    "模型": "MODEL",
    "托盘": "TRAY",
    "操控": "TOOL",
    "工具": "TOOL",
    "模块": "MODULE",
    "引擎": "AI",
    "常驻": "APP",
    "清理": "CLEAN",
    "加载": "LOAD",
    "界面": "UI",
    "窗口": "UI",
    "动画": "ANIM",
    "主题": "THEME",
    "错误": "ERR",
    "异常": "ERR",
    "权限": "PERM",
}

_ASCII_KIND = re.compile(r"^[A-Z][A-Z0-9_]{0,11}$")
# 想自己写模块/词形时用它：[Reader/Files]、[Load/ING]
_PAIR = re.compile(r"^[A-Za-z][A-Za-z0-9_]*/[A-Za-z][A-Za-z0-9_]*$")
_TAG = re.compile(r"^\[([^\[\]]{1,16})\]\s*(.*)$")
_BAD = re.compile(r"失败|错误|异常|Error|Traceback|拒绝|无效|找不到")
# 本模块自己排好的行：新格式（秒级 + [Load/ING]）、老格式（带毫秒、带圆括号）都认
_DONE = re.compile(
    r"^\[\d{2}:\d{2}:\d{2}(?:[:.]\d{3})?\]\s*\[[^\[\]]*?/[^\[\]]*?\]"
)

# 类型 → 第二个方括号里那个「模块」的名字：首字母大写，像 Minecraft 的 [Server thread/INFO]
_MODULE = {
    "CONFIG": "Config",
    "SETTINGS": "Settings",
    "WAKE": "Wake",
    "INPUT": "Input",
    "STARTUP": "Startup",
    "BOOT": "Boot",
    "LOG": "Log",
    "TTS": "Speak",
    "THREAD": "Thread",
    "SOUND": "Sound",
    "KEY": "Key",
    "VOICE": "Voice",
    "STATE": "State",
    "MODEL": "Model",
    "TRAY": "Tray",
    "TOOL": "Tool",
    "AI": "Think",
    "APP": "App",
    "CLEAN": "Clean",
    "LOAD": "Load",
    "UI": "Window",
    "ANIM": "Anim",
    "THEME": "Theme",
    "ERR": "Error",
    "WARN": "Warn",
    "PERM": "Perm",
    "INFO": "Info",
    "FILE": "File",
    "CMD": "Cmd",
    "NET": "Net",
    "CLIP": "Clip",
    "SURFACE": "Surface",
    "PARAM": "Param",
    "DOWNLOAD": "Download",
    "I18N": "Lang",
    "MODULE": "Module",
    "BRAIN": "Think",
    "MEM": "Memory",
}

# 缩写本来就该全大写，抬头时别给改成 Ui / Ai
_KEEP_CAPS = {"UI", "AI", "IO", "ID", "URL", "API", "GPU", "CPU", "VRAM", "TTS", "STT", "IPC"}

# 话说里带这些词，就说明这件事办完了：动名词换成过去式（ING → ED）
_ED_WORDS = re.compile(
    r"完成|已|就绪|成功|结束|退出|好了|关闭|保存|清空|装好|挂上|收起|停住|"
    r"done|ready|finished|ended|complete|loaded|closed|stopped|saved|wrote|registered|marked",
    re.IGNORECASE,
)
# 英文小写过去式结尾（cleared / started）；大写的不算，免得把 United 当成完事
_ED_SUFFIX = re.compile(r"\b(?!(?:need|speed|feed|indeed)\b)[a-z]{3,}ed\b")


def _done(task):
    """这句话像不像「已经做完了」。"""
    text = task or ""
    return bool(_ED_WORDS.search(text) or _ED_SUFFIX.search(text))


def stamp(at=None):
    """时间戳：方括号列表，时分秒三节，不掺毫秒。"""
    return (at or datetime.now()).strftime("[%H:%M:%S]")


def _title(word):
    """一个词的样子：普通词只把头一个字抬起来，ing / ed 这类整词大写。"""
    w = str(word).strip()
    if not w:
        return w
    if w.lower() in ("ing", "ed"):
        return w.upper()
    if w in _KEEP_CAPS:  # UI / AI 这种缩写本来就是大写，别再按单词改
        return w
    if w.isupper():  # MODULE、VOICE 这种标签：Module、Voice
        return w[:1] + w[1:].lower()
    return w[:1].upper() + w[1:]


def shape(kind, task=""):
    """拼第二个方括号：模块/词形。已经写成 Reader/Files 的原样抬一下头。"""
    pair = _PAIR.match(kind or "")
    if pair:
        head, form = pair.group(0).split("/", 1)
        return f"{_title(head)}/{_title(form)}"
    module = _MODULE.get(kind) or _title(kind) or "Info"
    done = kind in ("ERR", "WARN") or _done(task)
    return f"{module}/{'ED' if done else 'ING'}"


def kind_task(line):
    """把一行拆成（类型, 事情）。已经是排好格式的行原样放回去。"""
    text = str(line).rstrip("\r")
    if not text.strip():
        return None, ""
    if _DONE.match(text):
        return None, text  # 已经排好了，别再套一层
    match = _TAG.match(text)
    if match:
        tag, rest = match.group(1).strip(), match.group(2).strip()
        if _ASCII_KIND.match(tag) or _PAIR.match(tag):
            return tag, rest
        kind = _TAG_KIND.get(tag)
        if kind:
            return kind, rest
        return "INFO", text  # 不认识的标签：整行保留，类型归 INFO
    return ("ERR" if _BAD.search(text) else "INFO"), text


def _tidy(text):
    """一句话里不留两连空格（翻译按片段换完常留一道）。"""
    return re.sub(r" {2,}", " ", str(text or "")).strip()


def format_line(line):
    """排成 [时间] [模块/词形] 事情。空行原样返回空串。"""
    kind, task = kind_task(line)
    if kind is None:
        return task
    task = _tidy(_tr(task))
    return f"{stamp()} [{shape(kind, task)}] {task}".rstrip()


def _write(out):
    """一行排好的字：控制台一份、（开了调试日志时）文件再一份。

    每行之间停 LINE_GAP 秒——一下刷一整屏太快，字都看不清，
    停一停，滚起来像 Minecraft 那种日志流。
    """
    text = out + "\n"
    target = _orig_out if _orig_out is not None else sys.__stdout__
    if target is not None:
        try:
            target.write(text)
            target.flush()
        except Exception:
            pass
    if _fh is not None:
        try:
            _fh.write(text)
            _fh.flush()
        except Exception:
            pass
    if LINE_GAP > 0:
        time.sleep(LINE_GAP)


def say(kind, task):
    """直接指定一块打一行。kind 写中文（语音）、短词（VOICE），或者 Reader/Files 这种模块对。"""
    tag = str(kind).strip()
    if not (_ASCII_KIND.match(tag) or _PAIR.match(tag)):
        tag = _TAG_KIND.get(tag, "INFO")
    task = _tidy(_tr(task))
    _write(f"{stamp()} [{shape(tag, task)}] {task}".rstrip())


# 简写：写日志时少敲几个字，代码里读起来也顺
def log(kind, task):
    say(kind, task)


def warn(task):
    say("WARN", task)


def err(task):
    say("ERR", task)


def fail(task, exc=None):
    """失败的统一写法：带上异常类型和原文，别只剩一句「出错了」。"""
    if exc is None:
        say("ERR", task)
        return
    say("ERR", f"{task}：{type(exc).__name__} {exc}")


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
        """一行排好格式：控制台一份、日志文件再一份。

        查翻译时可能冒出「漏翻」告警。那行字不能直接 print——它绕回 write()
        会跟当前这把锁撞上。所以先让 i18n 攒着，这一行写完再原样补出去。
        """
        capture = _i18n is not None
        if capture:
            try:
                _i18n.begin_capture()
            except Exception:
                capture = False
        try:
            out = format_line(line)
        finally:
            warns = _i18n.end_capture() if capture else []
        for item in warns:
            self._raw(f"[WARN] missing translation: {item[:40]}")
        if not out:
            return
        self._raw(out)

    def _raw(self, text):
        """原样写一行，不再过格式。内部专用，免得又排一遍排回自己。"""
        try:
            self._orig.write(text + "\n")
            self._orig.flush()
        except Exception:
            pass
        if self._fh is not None:
            try:
                self._fh.write(text + "\n")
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
    global _fh, _installed, _orig_out, _orig_err, _name
    _name = name
    want_file = enabled() if force is None else force
    if _installed:
        if want_file and _fh is None:
            _fh = _open_file(name)
            for stream in (sys.stdout, sys.stderr):
                if isinstance(stream, _Tee):
                    stream.set_file(_fh)
            if _fh is not None:
                say("LOG", f"已开始落盘 {_fh.name}")
        elif not want_file and _fh is not None:
            stop()
        return _fh.name if _fh is not None else ""

    if want_file:
        _fh = _open_file(name)

    _orig_out, _orig_err = sys.stdout, sys.stderr
    sys.stdout = _Tee(sys.stdout, _fh)
    sys.stderr = _Tee(sys.stderr, _fh)
    _installed = True
    if _fh is not None:
        say("LOG", f"调试日志开着，写入 {_fh.name}")
        return str(_fh.name)
    say("LOG", "调试日志关着，只排在控制台（要落盘就去高级里打开）")
    return ""


def hook():
    """未捕获异常也排成同一格式：不然 Traceback 是一堆没头没尾的光板行。"""
    def report(exc_type, exc, tb):
        say("ERR", "未捕获的异常：")
        for line in "".join(traceback.format_exception(exc_type, exc, tb)).splitlines():
            say("ERR", line)

    sys.excepthook = report
    try:  # 子线程里的异常默认只打到 stderr，这里一并接管
        threading.excepthook = lambda arg: report(
            arg.exc_type, arg.exc_value, arg.exc_traceback
        )
    except Exception:
        pass


def _open_file(name):
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        _rotate(name)
        path = LOG_DIR / f"{name}-{datetime.now():%Y-%m-%d}.log"
        return path.open("a", encoding="utf-8", buffering=1)
    except Exception as exc:  # 日志本身不该拦住程序启动
        say("ERR", f"打不开日志文件：{exc}")
        return None


def stop():
    """关掉落盘（控制台的格式照旧）——设置里把开关拨回去时就地生效。"""
    global _fh
    with _lock:
        fh, _fh = _fh, None
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, _Tee):
            stream.set_file(None)
    say("LOG", "已停用落盘，只排在控制台")
    try:
        if fh is not None:
            fh.close()
    except Exception:
        pass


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

"""界面语言与日志语言：一套机制，两处用法。

翻译包放在 assets/languages/，一种语言一个 JSON：

    {
      "name": "English",
      "ui":  { "中文原文": "English text" },
      "log": { "中文片段": "english fragment" }
    }

不搞 key 表——直接拿「中文原文」当 key 去查，查不到就原样返回中文。
好处是代码里读到的永远是人话，漏翻的地方顶多还显示中文，不会冒出
en.some.key 这种鬼东西，也不会因为少一行就整块空白。

日志那半句用片段替换：日志里常带数字、路径，整句对不上，
就把表里的片段按长度从长到短整段换掉，剩下的专有名词保持原样。

配置里两个键（都在 config/startup/AuroraEcho.json）：
    "language"      界面语言：中文 / English，默认中文
    "log language"  日志语言：中文 / English，默认英文
"""

import json
import re
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]  # API-Engines -> 仓库根
LANG_DIR = ROOT / "assets" / "languages"
CONFIG_PATH = ROOT / "config" / "startup" / "AuroraEcho.json"

# ---------------- 可调常量：全部来自 config/params.json 的 i18n 节 ----------------
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))
import conf as _conf
# ---- 以下是 config/params.json 的默认值；conf.apply 会用那里的真实内容覆盖
# 只给静态检查和「配置丢了」兜底，改数值请改 config/params.json。
DEFAULT_LANGUAGE = '中文'
DEFAULT_LOG_LANGUAGE = 'English'
UI_LANGUAGES = ['中文', 'English']

_conf.apply(globals(), "i18n")

_FILES = {"中文": "zh.json", "English": "en.json"}

_lock = threading.Lock()
_packs = {}  # 语言 -> (mtime, {"ui": {}, "log": {}, "log_keys": [()]})
_cfg_cache = {"mtime": None, "cfg": {}}
_missing = set()  # 已经喊过"这句没翻"的中文原文，同一个只喊一次，别刷屏
_cap = threading.local()  # 排日志期间临时接管告警，见 begin_capture()


def begin_capture():
    """开始接管漏翻告警：排格式的线程先攒着，由 logbook 排完这一行再统一写。

    不接管的话，告警会 print 回 stdout → 又进 _Tee.write → 再查翻译，
    拿着同一把锁绕回来，就地锁死。
    """
    _cap.pending = []


def end_capture():
    """结束接管，把攒下的漏翻原文交出去。"""
    got = getattr(_cap, "pending", None)
    _cap.pending = None
    return got or []


def _note_missing(text):
    """记一条漏翻：正在排日志就攒着，平时就直接打一行告警。"""
    pending = getattr(_cap, "pending", None)
    if pending is not None:
        pending.append(str(text))
        return
    print(f"[WARN] missing translation: {str(text)[:40]}")

_CJK = re.compile(r"[\u3400-\u9fff]")  # 汉字：片段紧贴着它就算词内，别拆
# 一整段连续的中文（含中文标点）：日志翻译按段走，一段一个词条
_CJK_RUN = re.compile(r"[\u3400-\u9fff\u3000-\u303f\uff00-\uffef]+")

print(f"[I18N] language packs: {LANG_DIR}")


# ---------------- 配置 ----------------
def _config():
    """配置只在文件真的变过时重读；读不到就当空表，一切走默认值。"""
    try:
        mtime = CONFIG_PATH.stat().st_mtime
    except OSError:
        return {}
    if _cfg_cache["mtime"] == mtime:
        return _cfg_cache["cfg"]
    try:
        cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        if not isinstance(cfg, dict):
            cfg = {}
    except Exception:
        cfg = {}
    _cfg_cache["mtime"] = mtime
    _cfg_cache["cfg"] = cfg
    return cfg


def _pick(key, choices, default):
    value = str(_config().get(key) or default)
    return value if value in choices else default


def language():
    """界面语言。设置窗里一点，配置一落盘这里就换。"""
    return _pick("language", UI_LANGUAGES, DEFAULT_LANGUAGE)


def log_language():
    """日志语言。默认英文：排查时句子短、扫得快。"""
    return _pick("log language", UI_LANGUAGES, DEFAULT_LOG_LANGUAGE)


def is_english():
    return language() == "English"


# ---------------- 语言包 ----------------
def _load(lang):
    """读一个语言包，按 mtime 缓存；文件没有就返回空包（等于全中文）。"""
    name = _FILES.get(lang)
    if name is None:
        return {"ui": {}, "log": {}, "log_keys": []}
    path = LANG_DIR / name
    try:
        mtime = path.stat().st_mtime
    except OSError:
        return {"ui": {}, "log": {}, "log_keys": []}

    with _lock:
        cached = _packs.get(lang)
        if cached is not None and cached[0] == mtime:
            return cached[1]
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            raw = {}
        ui = raw.get("ui") if isinstance(raw, dict) else None
        log = raw.get("log") if isinstance(raw, dict) else None
        pack = {
            "ui": dict(ui) if isinstance(ui, dict) else {},
            "log": dict(log) if isinstance(log, dict) else {},
        }
        # 片段按下标长度从长到短，长的先换，短词才不会把长句拆坏
        pack["log_keys"] = sorted(pack["log"].items(), key=lambda kv: -len(kv[0]))
        _packs[lang] = (mtime, pack)
        return pack


def pack(lang=None):
    """拿一个语言包，给需要成批查表的调用方用（比如设置窗自查缺翻）。"""
    return _load(lang or language())


# ---------------- 查表 ----------------
def ui(text):
    """界面文案：中文原样返回，英文走字表。"""
    if not text:
        return text
    lang = language()
    if lang == "中文":
        return text
    table = _load(lang)["ui"]
    hit = table.get(str(text))
    if hit is None:
        # 漏翻的地方顶多还显示中文，但要留一条账，方便回头补
        key = str(text)
        if key not in _missing:
            _missing.add(key)
            _note_missing(key)
        return text
    return hit


def _quoted(body, start, end):
    """这一段是不是夹在引号里。引号里的多半是用户自己的词（唤醒词、名字），原样留。"""
    left = body[start - 1] if start > 0 else ""
    right = body[end] if end < len(body) else ""
    return left in "「“‘\"'" and right in "」”’\"'"


def _by_quote(run, table):
    """「在等『X』」这种：引号外那截照常查表，引号里原样留。

    唤醒词是用户自己填的，什么字都可能有，整段一定查不到；
    但前面的"在等"是固定词，能翻就翻，别让整句卡在中文上。
    """
    match = re.search(r"[「“‘\"'][^」”’\"']*[」”’\"']", run)
    if not match:
        return None
    head, mid, tail = run[: match.start()], match.group(0), run[match.end() :]

    def look(part):
        for name in ("log", "ui"):
            hit = table[name].get(part)
            if hit is not None:
                return hit
        return None

    h = "" if not head else look(head)
    t = "" if not tail else look(tail)
    if (head and h is None) or (tail and t is None):
        return None
    return f"{h or ''}{mid}{t or ''}"


def log_text(text):
    """日志里的任务那半句：整句先查，查不到就按「中文段」逐段换。

    中文模式直接返回；英文模式一个中文字都不该留——
    所以表是按「最长中文段」建的：把一句话切成一段段连续汉字，
    每段单独查表。数字、路径、变量夹在中间，原样不动。
    漏掉的段会打一条 [WARN] missing translation，方便回头补。

    拼回去时只在两边都是字母数字的地方补一个空格，
    免得「unpacked,239233841 bytes」黏在一起。
    """
    if not text:
        return text
    lang = log_language()
    if lang == "中文":
        return text
    table = _load(lang)
    body = str(text)
    hit = table["log"].get(body)
    if hit is not None:
        return hit
    pieces = []
    pos = 0
    for match in _CJK_RUN.finditer(body):
        if match.start() > pos:
            pieces.append(body[pos : match.start()])
        run = match.group(0)
        picked = table["log"].get(run)
        if picked is None:
            picked = table["ui"].get(run)  # 主题名这类只在界面表里挂着
        if picked is None:
            picked = _by_quote(run, table)
        if picked is None:
            if _quoted(body, match.start(), match.end()):
                picked = run  # 引号里是用户自己的词，留着，也别喊漏翻
            else:
                if run not in _missing:
                    _missing.add(run)
                    _note_missing(run)
                picked = run
        pieces.append(picked)
        pos = match.end()
    if pos < len(body):
        pieces.append(body[pos:])
    return _glue(pieces)


def _glue(pieces):
    """把碎块拼回一句：两边都是字母数字的，中间补一个空格。"""
    out = ""
    for piece in pieces:
        if not piece:
            continue
        if out and out[-1].isalnum() and piece[0].isalnum():
            out += " "
        out += piece
    return re.sub(r" {2,}", " ", out).strip()


# 老名字留着：早先的代码里写的是 tr(...)，别为改个名去翻整个仓库
tr = ui

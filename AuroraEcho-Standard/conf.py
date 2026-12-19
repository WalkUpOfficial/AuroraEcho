"""配置总入口：所有能调的数值、文字、颜色都住在 config/ 里，代码不留内置值。

分工：
  config/params.json              界面、动画、时序、字号、颜色（按模块分节）
  config/startup/AuroraEcho.json  用户设置（设置窗写的那份），其中 "params" 是高级操作里的覆盖表
  config/settings.defaults.json   用户设置的默认值（主程序和设置窗共用一份）
  config/options.json             下拉里能选的东西（引擎、音色、主题、语言、推理深度）

用法（模块顶上）：
    import conf
    conf.apply(globals(), "AuroraEcho")     # 把这一节的常量注入到模块全局
之后代码里直接用 WINDOW_WIDTH 这些名字，跟以前一模一样。
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PARAMS_FILE = ROOT / "config" / "params.json"
SETTINGS_FILE = ROOT / "config" / "startup" / "AuroraEcho.json"
DEFAULTS_FILE = ROOT / "config" / "settings.defaults.json"
OPTIONS_FILE = ROOT / "config" / "options.json"

# 这些键在 JSON 里是 "#RRGGBB" / "#RRGGBBAA"，注入时要转成 QColor
COLOR_KEYS = {
    "AuroraEcho": {"GREEN_CORE", "PEACH_CORE", "WAVE_CORE"},
    "Settings": {
        "GREEN", "BG_TOP", "BG_BOTTOM", "TEXT_COLOR", "TEXT_SELECTED",
        "HL_BG", "HL_BORDER", "HL_BAR", "TITLE_COLOR", "BTN_COLOR",
        "ROW_LABEL_COLOR", "ROW_DESC_COLOR", "TRACK_OFF", "TRACK_ON", "KNOB_COLOR",
    },
}

_cache = {}


def _read(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print(f"[CONF] {path.name} 不在，先按空表算")
        return {}
    except Exception as exc:
        print(f"[CONF] {path.name} 读不动：{type(exc).__name__} {exc}")
        return {}


def params(section):
    """某一节的常量表。"""
    if "params" not in _cache:
        _cache["params"] = _read(PARAMS_FILE)
    got = _cache["params"].get(section)
    return dict(got) if isinstance(got, dict) else {}


def all_params():
    """整份常量表（按节分好），高级操作页照着它列。"""
    if "params" not in _cache:
        _cache["params"] = _read(PARAMS_FILE)
    return {k: dict(v) for k, v in _cache["params"].items() if isinstance(v, dict)}


def overrides():
    """高级操作里改过的常量：写在用户设置的同名 "params" 键下。"""
    return _read(SETTINGS_FILE).get("params") or {}


def defaults():
    """用户设置的默认值。"""
    if "defaults" not in _cache:
        _cache["defaults"] = _read(DEFAULTS_FILE)
    return dict(_cache["defaults"])


def options(name):
    """下拉选项清单。"""
    if "options" not in _cache:
        _cache["options"] = _read(OPTIONS_FILE)
    got = _cache["options"].get(name)
    return got if got is not None else []


def _coerce(default, text):
    """把覆盖表里的字符串按默认值的类型解释，对不上返回 None。"""
    text = str(text).strip()
    if not text:
        return None
    if isinstance(default, bool):
        low = text.lower()
        if low in ("true", "1", "yes", "on"):
            return True
        if low in ("false", "0", "no", "off"):
            return False
        return None
    if isinstance(default, int):
        try:
            return int(float(text))
        except Exception:
            return None
    if isinstance(default, float):
        try:
            return float(text)
        except Exception:
            return None
    return text


def _color(value):
    from PyQt6.QtGui import QColor  # 只有界面进程需要，引擎那边可以不装 Qt

    if isinstance(value, str):
        text = value.strip()
        # 8 位色：JSON 里按 CSS 习惯写 #RRGGBBAA，而 QColor("#AARRGGBB") 是倒着读的，
        # 直接丢进去会把 alpha 当红色，绿开关会变成淡紫、灰轨道会变成黄。
        if len(text) == 9 and text.startswith("#"):
            try:
                r, g, b = int(text[1:3], 16), int(text[3:5], 16), int(text[5:7], 16)
                a = int(text[7:9], 16)
                return QColor(r, g, b, a)
            except ValueError:
                return QColor(text)
        return QColor(text)
    if isinstance(value, (list, tuple)) and len(value) >= 3:
        return QColor(*[int(v) for v in value[:4]])
    return value


def apply(namespace, section):
    """把 config/params.json 里这一节的常量注入模块全局，再套上高级操作的覆盖。"""
    table = params(section)
    if not table:
        print(f"[Conf/ING] no section {section}, keeping code defaults")
        return
    over = overrides()
    colors = COLOR_KEYS.get(section, set())
    for name, value in table.items():
        if name in over:
            fixed = _coerce(value, over[name])
            if fixed is None:
                print(f"[Conf/ING] override for {name} is {over[name]!r}, wrong type, using default")
            else:
                value = fixed
        if name in colors:
            try:
                value = _color(value)
            except Exception as exc:
                print(f"[Conf/ED] color for {name} failed: {exc}")
        namespace[name] = value
    print(f"[Conf/ED] section {section} injected {len(table)} constants")

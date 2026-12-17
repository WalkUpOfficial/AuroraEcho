"""把设置页「高级操作」里改过的常量，覆盖回程序里。

为什么不在源码上直接改：源码是给人看的，被程序来回改写迟早改乱注释和缩进。
所以这边只记一份覆盖表（配置里的 "params"），程序启动时按它把模块顶上的常量换掉。

只在类型对得上时才覆盖：本来是 int 的位置，有人填了 "abc"，宁可忽略也不能让程序
在启动第一步就崩。
"""

import json
from pathlib import Path

CONFIG = Path(__file__).resolve().with_name("config") / "startup" / "AuroraEcho.json"


def load():
    """读覆盖表；读不到就当没改过。"""
    try:
        raw = json.loads(CONFIG.read_text(encoding="utf-8"))
    except Exception as exc:
        print(f"[PARAM] 配置读不到，覆盖表当空：{exc}")
        return {}
    table = raw.get("params")
    return table if isinstance(table, dict) else {}


def convert(origin, text):
    """按原值的类型解释用户填的文字，对不上就返回 None 表示别动。"""
    text = str(text).strip()
    if not text:
        return None
    if isinstance(origin, bool):
        low = text.lower()
        if low in ("true", "1", "yes", "on"):
            return True
        if low in ("false", "0", "no", "off"):
            return False
        return None
    if isinstance(origin, int):
        try:
            return int(float(text))
        except Exception:
            return None
    if isinstance(origin, float):
        try:
            return float(text)
        except Exception:
            return None
    return text


def apply(namespace):
    """把覆盖表套到一个模块的 globals() 上，只认它本来就有的大写常量。"""
    table = load()
    if not table:
        print("[PARAM] 没有覆盖项")
        return
    for name, text in table.items():
        if name not in namespace:
            continue
        origin = namespace[name]
        if not isinstance(origin, (int, float, str, bool)):
            continue
        value = convert(origin, text)
        if value is None or type(value) is not type(origin):
            print(f"[PARAM] 跳过 {name}（{text!r} 跟原值的类型对不上）")
            continue
        namespace[name] = value
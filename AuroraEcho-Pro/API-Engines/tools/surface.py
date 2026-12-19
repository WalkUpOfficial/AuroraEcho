"""表面化操控：真的去按键、点鼠标、调音量、锁屏。

这是唯一一个会动到"用户眼前正在跑的东西"的工具，所以单独一项权限
（高级页那个"启用表面化操控"），默认关。

底层全部走 System32 那个库：keys / mouse / vol 已经处理好了虚拟键码、
特殊键名、修饰键按下与释放的顺序，这里只负责把中文指令翻译成调用，
不再自己碰 ctypes，免得两边各写一套按键映射、迟早对不上。

注意 import System32 很慢（它把 pygame、pyaudio、psutil 全拉进来，约 8 秒），
所以一律在 run() 里延迟导入，别拖慢程序启动。
"""

import os
import subprocess
import sys

# ---------------- 可调常量：全部来自 config/params.json 的 tool-surface 节 ----------------
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[2]))
_include = _Path(__file__).resolve().parents[2] / "assets" / "include"
if _include.is_dir() and str(_include) not in _sys.path:
    _sys.path.insert(0, str(_include))  # 自带的 System32 库在 assets/include
import conf as _conf
# ---- 以下是 config/params.json 的默认值；conf.apply 会用那里的真实内容覆盖
# 只给静态检查和「配置丢了」兜底，改数值请改 config/params.json。
ARGS = {'action': {'type': 'string', 'enum': ['press', 'click', 'move', 'scroll', 'volume', 'mute', 'lock', 'open', 'type'], 'description': 'press=按键；click=点击；move=移动鼠标；scroll=滚轮；volume=设音量；mute=静音；lock=锁屏；open=打开程序；type=打一段字'}, 'keys': {'type': 'string', 'description': '按键或组合键，用减号连：enter、esc、ctrl-v、alt-tab'}, 'text': {'type': 'string', 'description': 'action=type 时要打的字；action=open 时要打开的程序或路径'}, 'x': {'type': 'integer', 'description': '屏幕横坐标，action=click/move 时用'}, 'y': {'type': 'integer', 'description': '屏幕纵坐标，action=click/move 时用'}, 'button': {'type': 'string', 'description': 'left / right / middle，默认 left'}, 'times': {'type': 'integer', 'description': '点几下或滚几格，默认 1'}, 'value': {'type': 'integer', 'description': 'action=volume 时的音量，0 到 100'}}
DESC = '直接操作这台电脑：按键、组合键、点击鼠标、移动鼠标、滚轮、调音量、静音、锁屏、打开程序、打一段字。用户说“帮我按一下回车”“点那个按钮”“声音小一点”时用。'
NAME = 'surface'
PERM = 'surface control'
REQUIRED = ['action']
TITLE = '表面化操控'

_conf.apply(globals(), "tool-surface")


def _sys32():
    """延迟导入：这货一进来就是八秒，只有真要动手时才付这个代价。"""
    print("[SURFACE] 装载 System32 库（约 8 秒）")
    import System32

    return System32


def run(action, keys="", text="", x=None, y=None, button="left", times=1, value=None):
    action = (action or "").strip().lower()
    times = max(1, min(int(times or 1), 10))
    print(f"[SURFACE] 动作 {action}，按键 {keys!r}，次数 {times}")

    try:
        S = _sys32()
    except Exception as exc:
        print(f"[ERR] System32 库用不了：{exc}")
        return f"（System32 库用不了：{exc}）"

    try:
        if action == "press":
            if not keys:
                return "（没说按哪个键）"
            S.keys.key(keys)
            return f"已按下 {keys}"

        if action == "click":
            if x is not None and y is not None:
                S.mouse.move(int(x), int(y), 0.2)
            times = max(1, min(times, 4))
            if button == "right":
                S.mouse.right(times)
            elif button == "middle":
                S.mouse.middle()
            else:
                S.mouse.left(times)
            return f"已点击 {button} {times} 次"

        if action == "move":
            if x is None or y is None:
                return "（要移动鼠标得给横纵坐标）"
            S.mouse.move(int(x), int(y), 0.4)
            return f"鼠标移到 {int(x)}, {int(y)}"

        if action == "scroll":
            S.mouse.num("up" if str(value or "").startswith("up") else "down", times)
            return f"滚轮滚了 {times} 格"

        if action == "volume":
            level = 50 if value is None else max(0, min(100, int(value)))
            S.vol.set_vol(level)
            return f"音量调到 {level}"

        if action == "mute":
            S.vol.mute(True)
            return "已静音"

        if action == "lock":
            # System32 里没有整块锁屏接口，锁工作站在 user32 里
            subprocess.run(["rundll32.exe", "user32.dll,LockWorkStation"], check=False)
            return "已锁屏"

        if action == "open":
            target = (text or "").strip()
            if not target:
                return "（没说打开什么）"
            if os.path.exists(target):
                os.startfile(target)  # noqa: S606  路径存在就当文件/文件夹开
            else:
                subprocess.Popen(["cmd", "/c", "start", "", target], shell=False)
            return f"已打开 {target}"

        if action == "type":
            body = (text or "").strip()
            if not body:
                return "（没有要打的字）"
            # 中文没法用 keybd_event 直接敲，走剪贴板再粘贴最稳
            import pyperclip

            pyperclip.copy(body)
            S.keys.key("ctrl-v")
            return f"已输入 {body[:20]}{'…' if len(body) > 20 else ''}"

        return f"（不认识的动作：{action}）"
    except Exception as exc:
        print(f"[ERR] 表面化操控 {action} 失败：{exc}")
        return f"（{action} 执行失败：{exc}）"


if __name__ == "__main__":
    print(run("press", keys="f5"))

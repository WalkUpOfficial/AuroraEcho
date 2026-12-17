"""AuroraEcho —— 整个软件本体都在这一个文件里，这里是总控。

当前只做开场：建窗口 -> 标题 AuroraEcho -> 透明度淡到 0.5
-> 左边"正在加载" + 右边 Steam 式环形不确定进度条。

后面接引擎的接缝只有一个：finish_loading()。
"""

import json
import math
import importlib.util
import re
import subprocess
import shutil
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path
import System32
import os

from PyQt6.QtCore import (
    QEasingCurve,
    QElapsedTimer,
    QObject,
    QPointF,
    QRect,
    QRectF,
    Qt,
    QThread,
    QTimer,
    QUrl,
    pyqtSignal,
)
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QConicalGradient,
    QFont,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer, QVideoSink
from PyQt6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

# ---------------- 可调常量 ----------------
WINDOW_WIDTH = 800
WINDOW_HEIGHT = 500
CORNER = 20
LOADING_OPACITY = 0.5  # 加载阶段半透明，能透出桌面，一眼看出"还在准备"
REST_OPACITY = 1.0  # 加载完成 / 从托盘唤回后的正常不透明度
FADE_IN_MS = 420  # 窗口第一次出现在屏幕上：0 → 1 淡上来
# 出场时从 96% 长到 100%，像 Windows 开窗那一下；只在这一段里缩放，之后不再动
ENTRANCE_SCALE = 0.96
START_HOLD_MS = 1000  # 淡满之后先停一秒，让人看清这是什么，再压到 0.5
FADE_MS = 600  # 开场收尾：1.0 → 0.5，唤回时 0 → 1.0 也用这个时长
FADE_OUT_MS = 320  # 藏进托盘前淡出：→ 0
HIDE_DELAY_MS = 500  # 加载完成后停多久开始淡出，改成 0 就是立刻收
ANSWER_BASE_MS = 2400  # 答完至少留这么久再收窗口，够看清第一行
ANSWER_PER_CHAR_MS = 45  # 回答每多一个字多留一点，长的多给时间
ANSWER_MAX_MS = 12000  # 再长也不超过这个，别一直杵在屏幕上
INPUT_H = 38  # 窗口底下那个打字框的高度（动画条目"输入框渐变动画"就是它）

MODEL = "qwen3:8b"  # 和 API-Engines/Ollama-ai-engine.py 用同一个模型
WARM_PROMPT = "你好！请说中文！"

# 启动配置：跟着脚本走，不管从哪个目录启动都能找到
APP_DIR = Path(__file__).resolve().parent
CONFIG_PATH = APP_DIR / "config" / "startup" / "AuroraEcho.json"
SETTINGS_PATH = APP_DIR / "AuroraEcho-Settings.py"
VOICE_DIR = APP_DIR / "API-Engines" / "voice"
SOUND_DIR = APP_DIR / "assets" / "sound"

# 退出时还在跑的线程寄存在这儿：只要引用还在，解释器就不会提前回收它们
ORPHANS = []

def load_module(path, name):
    """按路径加载一个模块：voice 下面那些文件带减号、又不是包，只能这么引。"""
    print(f"[MODULE] loading module {name}")
    spec = importlib.util.spec_from_file_location(name, str(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def play_sound(filename, volume="65%"):
    """响一声，不挡路。

    mp3 交给 System32 那套（pygame 播，自己起线程，音量还能压一点）；
    wav 还是走 winsound。文件不在就当没这回事，音效永远不该让程序停住。
    """
    print(f"[SOUND] 播放音效 {filename}")
    path = SOUND_DIR / filename
    if not path.exists():
        return
    try:
        if path.suffix.lower() == ".mp3":
            System32.mpv.mp3.sound_music(str(path), volume)
            return
        import winsound

        winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_ASYNC)
    except Exception as exc:
        print("[音效] 播放失败：", exc)

DEFAULT_CONFIG = {
    "start with Settings": True,  # 加载完自动打开设置窗口
    "start with window": True,  # 启动时把主窗口显示出来
    "loading label": "正在加载...",
    "loaded label": "加载完成",
    "start animation": True,  # 开场动效
    "warm up ai": True,  # 启动时预热模型
    "auto start": False,  # 开机自启（由设置窗口写注册表）
    "stay in tray": True,  # 加载完藏进托盘常驻
    "animation": True,  # 动画总开关（设置窗口里那个）
    "animate input": True,  # 窗口底下那个打字框滑出来的动画
    "auto hide after answer": True,  # 答完自动收起窗口（鼠标停着/正在打字就先不收）
    # 外观：主题那页选的是哪一套
    "theme": "默认",
    "theme video": "",
    # 唤出：有没有声音、叫醒时响不响
    "wake sound": True,
    "wake chime": True,
    "wake popup": True,
    # 朗读：回答出来就念（引擎和音色在高级操作里选，这里只记开关）
    "auto speak": True,
    "custom tts": False,
    "tts engine": "系统自带",
    "tts voice": "",
    "ai provider": "Ollama（离线）",
    # 语言：界面一套、日志一套（日志默认英文，排查时句子短、扫得快）
    "language": "中文",
    "log language": "English",
}


def load_config():
    """读 startup 配置。

    文件缺失、JSON 半截、类型不对，一律退回默认值——
    一个配置文件不该有能力把整个软件拖死。
    """
    print("[CONFIG] 读取配置")
    cfg = dict(DEFAULT_CONFIG)
    try:
        raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print("[配置] 找不到配置文件，用默认值")
        return cfg
    except Exception as exc:
        print("[配置] 解析失败，用默认值：", exc)
        return cfg

    if not isinstance(raw, dict):
        print("[配置] 顶层不是对象，用默认值")
        return cfg

    for key, value in raw.items():
        if key not in DEFAULT_CONFIG:
            # 配置里新加的键（wake key、hotkey、权限那一堆）一律原样留着。
            # 以前这里只遍历默认表的键，等于把设置窗写进去的组合全丢了——
            # 快捷键"按了没反应"就是这么来的：读的时候就没了。
            cfg[key] = value
            continue
        default = DEFAULT_CONFIG[key]
        if isinstance(default, bool):
            if isinstance(value, bool):
                cfg[key] = value
            else:
                print(f"[配置] {key} 需要 true/false，收到 {value!r}，忽略")
        elif isinstance(value, (dict, list)):
            cfg[key] = value  # params 这种整块留着，别 str() 成一坨
        else:
            cfg[key] = str(value)
    return cfg

COLOR_TEXT = "#E6EEFF"
COLOR_DIM = "#8FA0BC"
COLOR_READY = "#7CF7D0"
COLOR_WARN = "#F0B36B"
STATUS_PT = 13  # "正在加载"的字号

# ---------------- 外观那个圆 ----------------
ORB_TICK_MS = 10  # 10ms 一帧，蠕动才跟得上声音
ORB_BLADES = 14  # 默认主题外面那圈瓣的数量
ORB_CORE = 0.26  # 实心核半径 = R × 这个
ORB_HALO = 1.16  # 外层柔光半径 = R × 这个
ORB_LEVEL_TAU = 0.16  # 音量平滑用的时间常数（秒），越小越灵敏也越抖
GREEN_CORE = QColor(74, 227, 138)
PEACH_CORE = QColor(255, 216, 227)
WAVE_CORE = QColor(150, 233, 255)


# ---------------- 动画驱动 ----------------
ANIM_HZ = 240  # 目标刷新率：Qt 自带动画定时器只有 ~60Hz，曲线会被切成台阶
ANIM_TICK_MS = 5  # 定时器间隔（毫秒）；真正的进度按经过的真实时间算，所以不受抖动影响

# 高级页里改过的常量在这里覆盖回来（只影响运行期，源码不动）
try:
    sys.path.insert(0, str(Path(__file__).resolve().parent))  # 从别处启动也能找到 params.py
    import params as _params

    _params.apply(globals())
except Exception as _exc:  # 没这个文件、配置坏了，都不该拦住启动
    print("[参数] 覆盖跳过：", _exc)


class Motion(QObject):
    """高帧率动画：定时器只负责喊"该算一帧了"，进度由真实时间决定。

    和 QPropertyAnimation 的区别：
      1. 每 5ms 一跳（约 200Hz 采样），曲线细到看不出台阶；
      2. 进度 = 已经过去的时间 / 总时长，机器卡一下也只是少画几帧，不会把动画拖长；
      3. on_frame 收到的已经是缓动后的值，调用方拿到就用。
    """

    def __init__(self, parent, on_frame, duration, curve=QEasingCurve.Type.Linear, on_done=None):
        super().__init__(parent)
        self._on_frame = on_frame
        self._on_done = on_done
        self._duration = max(1, int(duration))
        self._curve = curve if isinstance(curve, QEasingCurve) else QEasingCurve(curve)
        self._clock = QElapsedTimer()
        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.setInterval(ANIM_TICK_MS)
        self._timer.timeout.connect(self._tick)

    def start(self):
        self._clock.start()
        self._on_frame(self._curve.valueForProgress(0.0))
        self._timer.start()
        return self

    def stop(self):
        self._timer.stop()

    def _tick(self):
        t = min(1.0, self._clock.elapsed() / self._duration)
        self._on_frame(self._curve.valueForProgress(t))
        if t >= 1.0:
            self._timer.stop()
            if self._on_done is not None:
                self._on_done()


class SteamRing(QWidget):
    """Steam 那种环形不确定进度条：一段圆弧，头部亮、尾部淡出，整体顺时针匀速转。

    关键在于圆锥渐变的色标从"头部全亮"一路掉到 alpha 0，
    所以看着是一小截头亮尾消的光在跑，而不是两端都硬的弧。
    渐变角度定在 90°，和圆弧起点对齐，亮点才正好落在前端。
    """

    DIAMETER = 28
    LINE = 3.2
    SPEED = 300.0  # 度/秒，一圈约 1.2 秒

    # 圆锥渐变色标：0 处就是弧的头部
    STOPS = (
        (0.00, "#7CF7D0", 255),
        (0.12, "#5BD1FF", 240),
        (0.30, "#9E8CFF", 110),
        (0.50, "#9E8CFF", 0),
        (1.00, "#7CF7D0", 0),
    )
    # 发光层：(线宽倍数, 不透明度倍数)，宽而淡的那层撑出光晕
    GLOW = ((2.6, 0.12), (1.0, 1.00))

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(self.DIAMETER, self.DIAMETER)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

        self._angle = 0.0
        self._span = 300.0  # 弧长，完成时补到 360
        self._solid = 0.0  # 0=头亮尾消的渐变，1=整圈实色
        self._last = None
        self._done = False

        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.setInterval(ANIM_TICK_MS)  # ≈180fps，转起来才顺
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def complete(self):
        """加载结束：停止自转，圆弧补成整圈。"""
        print("[UI] 进度环走完")
        self._done = True

    def spin(self):
        """重新转起来：从"完成"的满圈退回半截发光，表示又在忙了。

        每次提问都要先转起来，不然"正在思考"只有一行字，看着像卡住了。
        """
        self._done = False
        self._solid = 0.0
        self._span = 300.0
        self._last = None
        if not self._timer.isActive():
            self._timer.start()
        self.update()

    def _tick(self):
        now = time.perf_counter()
        dt = ANIM_TICK_MS / 1000 if self._last is None else min(now - self._last, 0.1)
        self._last = now

        if not self._done:
            self._angle = (self._angle + self.SPEED * dt) % 360.0
        elif self._solid < 1.0:
            # 弧补到整圈，同时把尾部 alpha 拉到满，变成一条完整的彩色圆环
            self._span = min(360.0, self._span + 240.0 * dt)
            self._solid = min(1.0, self._solid + dt / 0.3)
        else:
            self._timer.stop()
            return
        self.update()

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        side = min(self.width(), self.height())
        rect = QRectF(0, 0, side, side)
        center = rect.center()
        # 半径留出最宽那层发光的半个线宽，否则会被控件边缘切掉
        radius = side / 2 - self.LINE * 1.45
        arc = QRectF(center.x() - radius, center.y() - radius, radius * 2, radius * 2)

        painter.translate(center)
        painter.rotate(self._angle)
        painter.translate(-center)

        for scale, alpha in self.GLOW:
            grad = QConicalGradient(center, 90.0)
            for pos, color, base in self.STOPS:
                c = QColor(color)
                # 先按完成度把尾部拉满，再乘发光层的整体透明度
                a = base * (1.0 - self._solid) + 255 * self._solid
                c.setAlpha(int(a * alpha))
                grad.setColorAt(pos, c)

            pen = QPen(QBrush(grad), self.LINE * scale)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.drawArc(arc, 90 * 16, int(self._span * 16))
        painter.end()


# ---------------- 全局快捷键 ----------------
# 用系统的 RegisterHotKey，而不是自己 hook 键盘：前者只在自己按到那个组合时
# 才被叫醒，不截别人的按键，也不需要管理员权限。
MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN = 0x0001, 0x0002, 0x0004, 0x0008
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312
WM_QUIT = 0x0012

HOTKEY_MODS = {
    "ctrl": MOD_CONTROL,
    "control": MOD_CONTROL,
    "alt": MOD_ALT,
    "shift": MOD_SHIFT,
    "win": MOD_WIN,
}

HOTKEY_KEYS = {
    "space": 0x20,
    "enter": 0x0D,
    "return": 0x0D,
    "tab": 0x09,
    "esc": 0x1B,
    "escape": 0x1B,
    "backspace": 0x08,
    "insert": 0x2D,
    "delete": 0x2E,
    "home": 0x24,
    "end": 0x23,
    "pageup": 0x21,
    "pagedown": 0x22,
    "up": 0x26,
    "down": 0x28,
    "left": 0x25,
    "right": 0x27,
    "-": 0xBD,
    "=": 0xBB,
    "[": 0xDB,
    "]": 0xDD,
    ";": 0xBA,
    "'": 0xDE,
    ",": 0xBC,
    ".": 0xBE,
    "/": 0xBF,
    "\\": 0xDC,
    "`": 0xC0,
}


def parse_hotkey(text):
    """把 "Ctrl+Alt+Space" 拆成 (修饰键位, 虚拟键码)；拆不出来返回 (None, None)。

    设置里存的是人看的字符串，系统要的是两个整数，这一层只管翻译。
    """
    print(f"[KEY] 解析快捷键 {text!r}")
    if not text:
        return None, None
    parts = [p.strip() for p in str(text).split("+") if p.strip()]
    if len(parts) < 2:
        return None, None  # 至少要一个修饰键，单键不捕获，免得把正常打字吃掉

    mods = 0
    for part in parts[:-1]:
        bit = HOTKEY_MODS.get(part.lower())
        if bit is None:
            return None, None
        mods |= bit

    key = parts[-1]
    vk = HOTKEY_KEYS.get(key.lower())
    if vk is None and len(key) == 1:
        char = key.upper()
        if char.isdigit() or ("A" <= char <= "Z"):
            vk = ord(char)
    if vk is None and key.upper().startswith("F") and key[1:].isdigit():
        number = int(key[1:])
        if 1 <= number <= 24:
            vk = 0x70 + number - 1
    if vk is None:
        return None, None
    return mods | MOD_NOREPEAT, vk


class HotkeyListener(QThread):
    """一条快捷键一条线程：RegisterHotKey 绑的是线程，消息循环也得在这个线程里跑。"""

    fired = pyqtSignal()
    failed = pyqtSignal(str)  # 注册不上时把组合抛出来，界面得让人看见

    def __init__(self, parent, spec):
        super().__init__(parent)
        self._spec = spec
        self._tid = 0
        self._stopping = False  # 停不停，只看这个旗子；WM_QUIT 只是来把它踢醒

    def run(self):
        print(f"[KEY] 开始监听 {self._spec}")
        if sys.platform != "win32" or self._stopping:
            return
        import ctypes
        from ctypes import wintypes

        mods, vk = parse_hotkey(self._spec)
        if mods is None:
            print("[快捷键] 这个组合不认：", self._spec)
            self.failed.emit(self._spec)
            return

        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32

        # 先把消息队列建出来再记 tid。顺序反过来会出大问题：
        # 线程刚起、还没进 GetMessage 时 PostThreadMessage 发来的 WM_QUIT 会被丢掉，
        # 于是 stop() 之后这条线程还杵在那儿，最后 Python 回收对象时报
        # "QThread: Destroyed while thread '' is still running"。
        probe = wintypes.MSG()
        user32.PeekMessageW(ctypes.byref(probe), None, 0, 0, 0)
        self._tid = kernel32.GetCurrentThreadId()
        if self._stopping:
            self._tid = 0
            return

        if not user32.RegisterHotKey(None, 1, mods, vk):
            print(f"[快捷键] {self._spec} 注册失败：可能被别的程序占了，或权限不够")
            self._tid = 0
            self.failed.emit(self._spec)
            return
        print("[快捷键] 已注册", self._spec)

        msg = wintypes.MSG()
        try:
            while not self._stopping and user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == WM_HOTKEY:
                    self.fired.emit()
                if self._stopping:
                    break
        finally:
            user32.UnregisterHotKey(None, 1)

    def stop(self):
        """先立旗子，再发 WM_QUIT 把 GetMessage 踢醒——跨线程不能直接 Unregister。"""
        print(f"[KEY] 停止监听 {self._spec}")
        self._stopping = True
        if not self._tid or sys.platform != "win32":
            return
        import ctypes

        ctypes.windll.user32.PostThreadMessageW(self._tid, WM_QUIT, 0, 0)


def blade(painter, center, angle, inner, length, width):
    """一片圆润的三角瓣：三个角都被二次曲线磨圆，像"胶囊尖"。

    inner 是根部离圆心的距离，故意留空——瓣要各自飘在核外面，
    不能和核连成一整块，不然就是一颗刺球，不是极光。
    """
    painter.save()
    painter.translate(center)
    painter.rotate(angle)
    painter.translate(inner, 0)
    path = QPainterPath()
    path.moveTo(length, 0)
    path.quadTo(length * 0.38, width * 0.60, 0.0, width * 0.50)
    path.quadTo(-length * 0.28, 0, 0.0, -width * 0.50)
    path.quadTo(length * 0.38, -width * 0.60, length, 0)
    painter.drawPath(path)
    painter.restore()


def _theme_label(name):
    """主题名按界面语言显示：日志里要英文，配置里存的是中文名。"""
    try:
        import i18n
        return i18n.ui(name)
    except Exception:
        return name


class OrbView(QWidget):
    """外观：中间一颗实心核，外面一圈瓣，听到声音就蠕动。

    四套主题是同一副骨架换画法：
      默认      绿核 + 一圈圆润的三角瓣，各自飘着、不连底
      桃花      粉核 + 张开的花瓣，另外一直往下飘落花
      波浪      一圈一圈的水波，声音越大浪越高
      自定义 MP4 把视频铺在下面，圆核浮在上面
    """

    def __init__(self, parent, cfg):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setMinimumSize(180, 160)
        self._theme = cfg.get("theme") or "默认"
        self._level = 0.0  # 麦克风的目标音量
        self._smooth = 0.0  # 平滑后的音量：直接拿原始值会一跳一跳
        self._phase = 0.0  # 内部时钟，蠕动和旋转都靠它
        self._last = time.perf_counter()
        self._frame = None  # 自定义 MP4 当前的画面
        self._player = None
        self._video_note = ""
        self._falling = [
            {
                "x": (i * 0.37) % 1.0,
                "y": (i * 0.23) % 1.0,
                "speed": 0.05 + (i % 5) * 0.013,
                "sway": 0.6 + (i % 4) * 0.35,
                "size": 3.0 + (i % 3) * 1.4,
                "spin": (i % 7) * 0.5,
            }
            for i in range(14)
        ]
        self.load_theme(self._theme, cfg.get("theme video") or "")

        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.setInterval(ORB_TICK_MS)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    # ---------------- 外部接口 ----------------
    def set_level(self, value):
        """耳朵每 0.25 秒报一次音量，这里只存目标值，渲染时自己追。"""
        self._level = max(0.0, min(1.0, float(value or 0)))

    def load_theme(self, name, video=""):
        print(f"[THEME] loading theme {_theme_label(name)}")
        self._theme = name or "默认"
        if self._theme == "自定义 MP4":
            self._load_video(video)
        elif self._player is not None:
            self._player.stop()
            self._player = None
            self._frame = None
        self.update()

    def _load_video(self, path):
        """视频只当背景，不吃声音；文件没了就退回一张提示卡，不空着。"""
        print(f"[THEME] 加载背景视频 {path}")
        self._frame = None
        if not path:
            self._video_note = "还没选视频：设置 → 外观 → 选择视频"
            return
        if not Path(path).exists():
            self._video_note = "视频文件找不到了"
            return
        self._video_note = ""
        player = QMediaPlayer(self)
        audio = QAudioOutput(self)
        audio.setMuted(True)  # 背景视频不发声，声音只留给唤醒和回答
        player.setAudioOutput(audio)
        sink = QVideoSink(self)
        player.setVideoSink(sink)
        sink.videoFrameChanged.connect(self._on_frame)
        player.setLoops(QMediaPlayer.Loops.Infinite)
        player.setSource(QUrl.fromLocalFile(path))
        player.play()
        self._player = player

    def _on_frame(self, frame):
        if frame is not None and frame.isValid():
            self._frame = frame.toImage()
            self.update()

    # ---------------- 时钟 ----------------
    def _tick(self):
        now = time.perf_counter()
        dt = min(0.1, now - self._last)  # 卡了一下也别让相位跳一大步
        self._last = now

        # 音量追目标值：声音一起来它就鼓，安静了就慢慢收
        k = min(1.0, dt / ORB_LEVEL_TAU)
        self._smooth += (self._level - self._smooth) * k
        if self._smooth < 0.002:
            self._smooth = 0.0

        self._phase += dt * (0.7 + self._smooth * 5.5)
        for p in self._falling:
            p["y"] += p["speed"] * dt * (1.0 + self._smooth)
            if p["y"] > 1.06:
                p["y"] = -0.06
                p["x"] = (p["x"] + 0.41) % 1.0
        self.update()

    # ---------------- 绘制 ----------------
    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        rect = QRectF(self.rect())
        side = min(rect.width(), rect.height())
        center = rect.center()
        radius = side * 0.38

        if self._theme == "桃花":
            self._paint_peach(painter, center, radius)
        elif self._theme == "波浪":
            self._paint_wave(painter, center, radius)
        elif self._theme == "自定义 MP4":
            self._paint_video(painter, rect, center, radius)
        else:
            self._paint_default(painter, center, radius)
        painter.end()

    def _halo(self, painter, center, radius, color):
        """核外面那层柔光：有没有它，差别就是"一块色块"和"一个在发光的东西"。"""
        halo = QRadialGradient(center, radius * ORB_HALO)
        alpha = 50 + int(75 * self._smooth)
        halo.setColorAt(0.0, QColor(color.red(), color.green(), color.blue(), alpha))
        halo.setColorAt(0.55, QColor(color.red(), color.green(), color.blue(), alpha // 3))
        halo.setColorAt(1.0, QColor(color.red(), color.green(), color.blue(), 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(halo)
        painter.drawEllipse(center, radius * ORB_HALO, radius * ORB_HALO)

    def _core(self, painter, center, radius, color):
        grad = QRadialGradient(
            QPointF(center.x() - radius * 0.04, center.y() - radius * 0.05), radius * 0.32
        )
        grad.setColorAt(0.0, color.lighter(135))
        grad.setColorAt(1.0, color)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(grad)
        painter.drawEllipse(center, radius * ORB_CORE, radius * ORB_CORE)

    def _paint_default(self, painter, center, radius):
        lv = self._smooth
        self._halo(painter, center, radius, GREEN_CORE)

        painter.setPen(Qt.PenStyle.NoPen)
        for i in range(ORB_BLADES):
            wobble = math.sin(self._phase * 1.9 + i * 0.83)
            angle = i * 360.0 / ORB_BLADES + self._phase * 8.0
            inner = radius * (0.52 + 0.035 * wobble) + radius * 0.10 * lv
            length = radius * (0.24 + 0.10 * lv + 0.05 * wobble)
            width = radius * (0.19 + 0.035 * wobble)
            alpha = int(70 + 60 * (0.5 + 0.5 * wobble) + 60 * lv)
            painter.setBrush(QColor(74, 227, 138, min(235, alpha)))
            blade(painter, center, angle, inner, length, width)

        # 核外面一圈很淡的环，把核和瓣隔开，不然看着是散的
        ring = QColor(124, 247, 208, 60 + int(60 * lv))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(ring, 1.4))
        painter.drawEllipse(center, radius * 0.40, radius * 0.40)

        self._core(painter, center, radius, GREEN_CORE)

    def _paint_peach(self, painter, center, radius):
        lv = self._smooth
        self._halo(painter, center, radius, QColor(255, 170, 200))

        painter.setPen(Qt.PenStyle.NoPen)
        for i in range(6):  # 六片主瓣，张开一点，像一朵正面朝人的桃花
            wobble = math.sin(self._phase * 1.3 + i * 1.05)
            angle = i * 60.0 + self._phase * 4.0
            inner = radius * (0.30 + 0.02 * wobble)
            length = radius * (0.46 + 0.09 * lv + 0.04 * wobble)
            width = radius * (0.34 + 0.05 * wobble)
            alpha = int(165 + 60 * lv)
            painter.setBrush(QColor(255, 156, 190, min(232, alpha)))
            blade(painter, center, angle, inner, length, width)

        # 落花：一直往下飘，飘出底就从上头再来一片
        rect = QRectF(self.rect())
        for p in self._falling:
            x = rect.x() + (p["x"] + math.sin(self._phase * p["sway"] + p["spin"]) * 0.02) * rect.width()
            y = rect.y() + p["y"] * rect.height()
            painter.save()
            painter.translate(x, y)
            painter.rotate(self._phase * 40 + p["spin"] * 60)
            painter.setBrush(QColor(255, 196, 214, 130))
            painter.drawEllipse(QPointF(0, 0), p["size"], p["size"] * 0.66)
            painter.restore()

        self._core(painter, center, radius, PEACH_CORE)

    def _paint_wave(self, painter, center, radius):
        """一圈一圈的水波：每个环单独一条闭合曲线，振幅跟着音量走。"""
        lv = self._smooth
        self._halo(painter, center, radius, QColor(91, 209, 255))

        for k in range(6):
            base = radius * (0.34 + k * 0.115)
            amp = radius * (0.012 + 0.075 * lv) * (1.0 - k * 0.09)
            alpha = int((150 - k * 18) * (0.55 + 0.45 * lv))
            pen = QPen(QColor(120, 226, 255, max(25, alpha)), 1.5 if k else 2.0)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)

            path = QPainterPath()
            for step in range(0, 145):
                a = step / 144 * math.tau
                wave = math.sin(a * 5 + self._phase * 2.4 - k * 0.8)
                r = base + amp * wave
                pt = QPointF(center.x() + math.cos(a) * r, center.y() + math.sin(a) * r)
                path.moveTo(pt) if step == 0 else path.lineTo(pt)
            painter.drawPath(path)

        self._core(painter, center, radius, WAVE_CORE)

    def _paint_video(self, painter, rect, center, radius):
        """视频铺满这个控件（等比裁切），上面压一层暗，圆核才看得清。"""
        if self._frame is not None:
            image = self._frame
            scale = max(rect.width() / image.width(), rect.height() / image.height())
            size = QRectF(0, 0, image.width() * scale, image.height() * scale)
            size.moveCenter(rect.center())
            clip = QPainterPath()
            clip.addRoundedRect(rect.adjusted(1, 1, -1, -1), 18, 18)
            painter.setClipPath(clip)
            painter.drawImage(size, image)
            painter.setClipping(False)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(6, 10, 16, 96))
            painter.drawPath(clip)

        lv = self._smooth
        self._halo(painter, center, radius, QColor(240, 248, 255))
        painter.setPen(Qt.PenStyle.NoPen)
        for i in range(8):
            wobble = math.sin(self._phase * 1.6 + i * 1.0)
            painter.setBrush(QColor(255, 255, 255, int(70 + 40 * (0.5 + 0.5 * wobble) + 40 * lv)))
            blade(
                painter,
                center,
                i * 45.0 + self._phase * 6.0,
                radius * (0.50 + 0.03 * wobble),
                radius * (0.22 + 0.08 * lv),
                radius * 0.13,
            )
        self._core(painter, center, radius, QColor(214, 255, 232))

        if self._frame is None:
            painter.setFont(QFont("Microsoft YaHei UI", 9))
            painter.setPen(QColor(210, 222, 232, 200))
            painter.drawText(
                rect.adjusted(0, 0, 0, -14),
                Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignBottom,
                self._video_note,
            )


class CloseButton(QWidget):
    """自绘的关闭叉：不依赖字体里的 ✕ 字形，悬停/按下自己描。"""

    def __init__(self, parent=None, size=28):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("关闭")
        self._hover = False
        self._pressed = False

    def enterEvent(self, _event):
        self._hover = True
        self.update()

    def leaveEvent(self, _event):
        self._hover = False
        self._pressed = False
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._pressed = True
            self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._pressed:
            self._pressed = False
            self.update()
            self.window().close()

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        rect = QRectF(self.rect())
        if self._pressed or self._hover:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, 40 if self._pressed else 22))
            painter.drawEllipse(rect)

        color = QColor(220, 232, 255) if self._hover else QColor(108, 122, 147)
        pen = QPen(color, 1.4)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)

        center = rect.center()
        arm = 4.5
        painter.drawLine(
            QPointF(center.x() - arm, center.y() - arm),
            QPointF(center.x() + arm, center.y() + arm),
        )
        painter.drawLine(
            QPointF(center.x() + arm, center.y() - arm),
            QPointF(center.x() - arm, center.y() + arm),
        )
        painter.end()


def make_tray_pixmap():
    """没有图标文件，托盘图标直接画：极光弧 + 透明底。"""
    print("[TRAY] 画托盘图标")
    size = 64
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    rect = QRectF(7, 7, size - 14, size - 14)

    grad = QConicalGradient(rect.center(), 90.0)
    grad.setColorAt(0.00, QColor(124, 247, 208))
    grad.setColorAt(0.35, QColor(91, 209, 255))
    grad.setColorAt(0.70, QColor(158, 140, 255))
    grad.setColorAt(1.00, QColor(124, 247, 208))

    pen = QPen(QBrush(grad), 8)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    painter.setPen(pen)
    painter.drawArc(rect, 90 * 16, 280 * 16)
    painter.end()
    return pix


class AskField(QLineEdit):
    """窗口底下那个打字框：不方便说话的时候就打在这里，Enter 送出去。

    Esc 在这里只管自己：有字先清字，没字就放手（退回窗口处理），
    不能一按 Esc 把整个窗口关了——那等于把正在打的半句话也扔了。
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setPlaceholderText("不方便说话？在这儿打字，Enter 送出")
        self.setClearButtonEnabled(True)
        self.setFixedHeight(INPUT_H)
        self.setStyleSheet(
            "QLineEdit{"
            "color:#DCE7F2;font-size:11pt;"
            "background:rgba(255,255,255,12);"
            "border:1px solid rgba(255,255,255,30);"
            "border-radius:11px;padding:4px 12px;"
            "selection-background-color:rgba(124,247,208,90);"
            "}"
            "QLineEdit:focus{border:1px solid rgba(124,247,208,120);"
            "background:rgba(255,255,255,20);}"
        )

    def keyPressEvent(self, event):
        print("[INPUT] 输入框按键")
        if event.key() == Qt.Key.Key_Escape:
            if self.text():
                self.clear()  # 先清这一句，别把整句连同窗口一起丢掉
            else:
                self.clearFocus()
            return
        super().keyPressEvent(event)


class AskThread(QThread):
    """把一句话丢给引擎去算：本地模型要好几秒，绝不能堵住界面线程。"""

    done = pyqtSignal(str)

    def __init__(self, parent, asker, text):
        super().__init__(parent)
        self._asker = asker
        self._text = text

    def run(self):
        print("[AI] 提问线程开始")
        try:
            self.done.emit(self._asker.ask(self._text))
        except Exception as exc:
            self.done.emit(f"（出错了：{exc}）")


class SpeechThread(QThread):
    """把回答送去 Edge TTS 合成：要联网，几百毫秒到几秒，不能堵界面。"""

    ready = pyqtSignal(str)  # 合成好的 mp3 路径
    failed = pyqtSignal(str)

    def __init__(self, parent, tts, text, voice):
        super().__init__(parent)
        self._tts = tts
        self._text = text
        self._voice = voice

    def run(self):
        print("[TTS] 朗读线程开始")
        try:
            self.ready.emit(self._tts.synth_edge(self._text, self._voice))
        except Exception as exc:
            self.failed.emit(str(exc))


class LoadingThread(QThread):
    """"正在加载"背后真正在干的活：起托盘 + 预热模型。

    两件事都放这儿，是因为 import System32 一个人就要 8 秒
    （vosk、pygame、pyaudio 全被它拖进来），而这段时间窗口已经显示、
    圆环正在转——正好拿来把托盘和模型都准备好。
    """

    done = pyqtSignal(bool, bool)  # (模型就绪, 托盘就绪)
    progress = pyqtSignal(str)  # 解压语音模型时的进度，直接顶到"正在加载"那行字上

    def __init__(self, window):
        super().__init__(window)
        self._window = window

    def run(self):
        began = time.perf_counter()
        print("[LOAD] 加载线程开始：先解语音模型，再起托盘、预热")
        self._unpack_voice()  # 先解语音模型：解压那 7 秒正好塞进加载阶段
        tray_ok = self._start_tray()
        model_ok = self._warm_model()
        print(f"[LOAD] loader finished: model {'ok' if model_ok else 'not ready'}, "
              f"tray {'ok' if tray_ok else 'failed'}, took {time.perf_counter() - began:.2f} s")
        self.done.emit(model_ok, tray_ok)

    def _unpack_voice(self):
        """把仓库里的 xz 两卷解成 onnx。

        以前是等耳朵起来才解，第一次唤醒要干等 7 秒；现在挪到加载阶段，
        窗口本来就显示"正在加载"，这段时间正好拿来解压，用户看着就是
        加载慢一点，不会卡在唤醒那一刻。
        """
        print("[VOICE] 检查语音模型")
        try:
            listen = load_module(VOICE_DIR / "listen.py", "ae_voice_listen")
        except Exception as exc:
            print("[语音] 解压模块加载失败：", exc)
            return False
        try:
            had = listen.MODEL_FILE.exists()
        except Exception:
            had = True
        print("[VOICE] 语音模型", "已经在盘上" if had else "要现解，先拼两卷再解")
        step = {"last": -1}

        def report(text):
            # 进度一条条落进日志太吵：每 10% 记一次，正好对得上真机那串百分比
            try:
                pct = int(str(text).rsplit(None, 1)[-1].rstrip("%"))
            except Exception:
                pct = None
            if pct is not None and pct // 10 != step["last"]:
                step["last"] = pct // 10
                print(f"[VOICE] 解压进度 {pct}%")
            self.progress.emit(text)

        try:
            ok, why = listen.ensure_model(report)
        except Exception as exc:
            ok, why = False, str(exc)
        if not ok:
            print("[语音] 模型没准备好：", why)
            return False
        print("[VOICE] 语音模型已就绪")
        if not had:
            # 解完了把字还回"正在加载..."，别让加载行一直停在 100%
            window = self._window
            self.progress.emit(window._cfg["loading label"] if window else "")
        return True

    def _start_tray(self):
        print("[TRAY] 启动托盘")
        try:
            import System32
        except Exception as exc:
            print("[托盘] 导入 System32 失败：", exc)
            return False

        window = self._window
        try:
            System32.OnSystemTray(
                title="AuroraEcho",
                icon=window.tray_icon_path,
                menus={
                    "显示 AuroraEcho": lambda icon, item: window.tray_show.emit(),
                    "打开设置": lambda icon, item: window.tray_settings.emit(),
                    "查看日志": lambda icon, item: window.tray_logs.emit(),
                },
                on_exit=window.tray_quit.emit,
                left_button="Auto",
            )
        except Exception as exc:
            print("[托盘] 启动失败：", exc)
            return False
        print("[TRAY] 托盘已挂上，右键有显示/设置/查看日志")
        return True

    def _warm_model(self):
        print("[MODEL] 预热模型")
        if not str(self._window._cfg.get("ai provider") or "").startswith("Ollama"):
            print("[预热] 当前不是本地 Ollama，跳过")
            return True
        if not self._window._cfg.get("warm up ai", True):
            print("[预热] 配置关闭，跳过")
            return True
        try:
            import ollama

            began = time.perf_counter()
            print(f"[MODEL] 开始预热 {MODEL}，常驻显存")
            ollama.generate(
                model=MODEL,
                prompt=WARM_PROMPT,
                keep_alive=-1,  # 常驻显存：问完一句不放，等程序退出再统一卸
                options={"num_predict": 1},  # 只为触发加载，不必真生成一整段
            )
            print(f"[MODEL] 预热完成，用时 {time.perf_counter() - began:.2f} 秒")
            return True
        except Exception as exc:
            print("[预热失败]", exc)
            return False


class AuroraEchoWindow(QWidget):
    # 托盘的回调在 pystray 的线程里跑，一律用信号递回主线程再动界面
    tray_show = pyqtSignal()
    tray_settings = pyqtSignal()
    tray_logs = pyqtSignal()
    tray_quit = pyqtSignal()
    # 耳朵在监听线程里跑，同样只能通过信号回主线程
    voice_level = pyqtSignal(float)
    voice_woke = pyqtSignal()
    voice_heard = pyqtSignal(str)
    voice_status = pyqtSignal(str)
    voice_unclear = pyqtSignal()
    answer_ready = pyqtSignal(str)

    def __init__(self, config=None):
        print("[UI] 开始搭主窗口")
        super().__init__()
        self._cfg = config or load_config()
        if not self._cfg.get("animation", True):
            self._cfg["start animation"] = False  # 总开关关了，开场动效一律不走
        self.setWindowTitle("AuroraEcho")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.resize(WINDOW_WIDTH, WINDOW_HEIGHT)
        self.setMinimumSize(560, 300)

        self._drag_origin = None
        self._loading_done = False
        self._hidden = False
        self._tray_ready = False
        self._opacity_armed = False  # 开场那一秒是否已经开始数

        self.tray_show.connect(self._show_from_tray)
        self.tray_settings.connect(self._open_settings)
        self.tray_logs.connect(self._open_logs)
        self.tray_quit.connect(self._quit)
        self.voice_level.connect(self._on_level)
        self.voice_woke.connect(self._on_woke)
        self.voice_heard.connect(self._on_heard)
        self.voice_status.connect(self._on_voice_status)
        self.voice_unclear.connect(self._on_unclear)
        self.answer_ready.connect(self._show_answer)

        self._asker = None
        self._ask_thread = None
        self._ear = None
        self._listen = None  # 语音模块，退出时用它的 purge_model 清缓存
        self._hotkeys = {}
        self._registry = None
        self._quitting = False  # 收尾开始之后，迟到的回答不再往界面上贴

        # 朗读：模块按需装；系统嗓子走子进程，Edge 走合成成 mp3 再播
        self._tts = None
        self._speech = None
        self._speech_proc = None
        self._speech_text = ""
        self._speech_file = ""
        self._voice_player = QMediaPlayer(self)
        self._voice_out = QAudioOutput(self)
        self._voice_out.setVolume(0.9)
        self._voice_player.setAudioOutput(self._voice_out)
        self._voice_player.mediaStatusChanged.connect(self._on_speech_status)

        # 答完自动收窗口的计时器：每次提问/打字/鼠标进来都要掐掉重排
        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self._auto_hide)

        self._build()
        self._center_on_screen()
        self._fade_to_rest()
        self._start_voice()
        self._start_hotkeys()
        self._watch_config()
        self._start_loading()

    # ---------------- 界面 ----------------
    def _build(self):
        print("[UI] 摆放主窗口控件")
        root = QVBoxLayout(self)
        root.setContentsMargins(40, 22, 40, 36)
        root.setSpacing(0)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.addStretch(1)
        top.addWidget(CloseButton(self))
        root.addLayout(top)

        root.addStretch(2)

        title = QLabel("AuroraEcho", self)
        title_font = QFont("Segoe UI", 20, QFont.Weight.Light)
        title_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 6)
        title.setFont(title_font)
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet("color:" + COLOR_TEXT + ";")
        root.addWidget(title)

        # 中间那个圆：声音一进来就蠕动，占掉中间所有空余高度
        self._orb = OrbView(self, self._cfg)
        root.addWidget(self._orb, 12)

        # "正在加载" + 环形进度条，整组水平居中
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(14)
        row.addStretch(1)
        self._label = QLabel(self._cfg["loading label"], self)
        self._label.setStyleSheet(
            "color:" + COLOR_DIM + f";font-size:{STATUS_PT}pt;"
        )
        row.addWidget(self._label, 0, Qt.AlignmentFlag.AlignVCenter)
        self._ring = SteamRing(self)
        row.addWidget(self._ring, 0, Qt.AlignmentFlag.AlignVCenter)
        row.addStretch(1)
        root.addLayout(row)

        # 回答那块：平时高度 0，答完才撑开，不占位置
        self._answer = QLabel("", self)
        self._answer.setWordWrap(True)
        self._answer.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self._answer.setStyleSheet(
            "color:#DCE7F2;font-size:10pt;"
            "background:rgba(255,255,255,10);border-radius:10px;padding:8px 12px;"
        )
        self._answer.setMaximumHeight(96)
        self._answer.hide()
        root.addSpacing(10)
        root.addWidget(self._answer)

        # 打字框：实在不方便开口的时候用，位置就在窗口最底下。
        # 开场"正在加载"那个窗口里不出现——那时候还没轮到提问，露个空框只会碍眼，
        # 等真被叫出来（唤醒词 / 快捷键）才由 _reveal_input() 滑出来。
        root.addSpacing(12)
        self._input = AskField(self)
        self._input.returnPressed.connect(self._send_typed)
        self._input.textChanged.connect(self._cancel_auto_hide)
        self._input.setFixedHeight(0)  # 平时是收起的，真正唤出时才展开
        self._input.hide()  # 加载阶段连"占位"都不要，窗口上只能有加载状态
        root.addWidget(self._input)

        root.addStretch(1)

    # ---------------- 开场动效 ----------------
    def _animate_opacity(self, start, end, duration, on_finished=None):
        """统一的透明度过渡：开场、藏进托盘、从托盘唤起都走它。

        用自研的高帧率驱动，不走 Qt 那套 ~60Hz 的动画定时器，
        淡入淡出才是一条平滑的坡，而不是看得见的几个台阶。
        """
        print(f"[ANIM] 透明度 {start} → {end}，{duration}ms")
        total = end - start
        prev = getattr(self, "_opacity_anim", None)
        if prev is not None:
            prev.stop()  # 上一段还没跑完就先掐掉，免得两个一起改透明度
        self._opacity_anim = Motion(
            self,
            lambda v: self.setWindowOpacity(start + total * v),
            duration,
            QEasingCurve.Type.OutCubic,
            on_finished,
        ).start()

    def _fade_to_rest(self):
        """开场：从全透明淡到满，停一秒，再慢慢压到 0.5 透出桌面。

        直接从 0.5 蹦出来像"没加载好"；先实一下再退下去，
        才像"东西在这儿，只是先退到后面"。
        """
        print("[ANIM] 开场：从全透明起步")
        if not self._cfg["start animation"]:
            self.setWindowOpacity(LOADING_OPACITY)  # 关掉动效就直接以半透明出现
            return

        self.setWindowOpacity(0.0)  # 从全透明起步，等 show() 之后淡上来
        self._opacity_armed = False  # 计时等真正 show() 那一刻再起，不是构造时

    def _animate_entrance(self):
        """开场那一下：淡入 + 从 96% 长到 100%，仿 Windows 开窗。

        缩放和透明度共用同一条时间轴，所以看着是一起"撑开"，不会先亮后大。
        只在这 0.42 秒里改几何：摘要是窗口尺寸，之后再也不碰，
        免得内容一直重排版、圆角和字重都在抖。
        """
        print(f"[ANIM] 开场：淡入 + 从 {ENTRANCE_SCALE:.0%} 缩小进场")
        base = QRect(self.geometry())
        prev = getattr(self, "_entrance_anim", None)
        if prev is not None:
            prev.stop()
        self._entrance_anim = Motion(
            self,
            lambda v: self._entrance_frame(base, v),
            FADE_IN_MS,
            QEasingCurve.Type.OutQuint,
            self._hold_then_settle,
        ).start()

    def _entrance_frame(self, base, v):
        """一帧：围绕中心放大到 100%，同时把透明度推上去。"""
        grow = ENTRANCE_SCALE + (1.0 - ENTRANCE_SCALE) * v
        w = max(1, int(round(base.width() * grow)))
        h = max(1, int(round(base.height() * grow)))
        box = QRect(0, 0, w, h)
        box.moveCenter(base.center())
        self.setGeometry(box)
        self.setWindowOpacity(min(1.0, v))

    def showEvent(self, event):
        """窗口第一次真的出现在屏幕上：从这里开始淡入 + 放大，再数那一秒。

        不能在 __init__ 里就排定时器——构造窗口要好几秒（托盘图标、System32 那堆导入），
        等 app.exec() 跑起来时那一秒早就过去了，窗口一露脸就开始淡，等于没停。
        """
        print("[UI] 窗口第一次显示，开始淡入")
        super().showEvent(event)
        if self._cfg.get("start animation") and not self._opacity_armed:
            self._opacity_armed = True
            self._animate_entrance()

    def _hold_then_settle(self):
        """淡满之后停一秒，再把不透明度压到 LOADING_OPACITY。"""
        print("[ANIM] 淡满后停一秒，再压到半透明")
        def settle():
            if not self.isVisible() or self._quitting:
                return  # 这一秒里已经被收进托盘、或者已经在退出了，别再往回改透明度
            self._animate_opacity(1.0, LOADING_OPACITY, FADE_MS)

        QTimer.singleShot(START_HOLD_MS, settle)

    def _reveal_input(self):
        """打字框出场：从 0 高度滑到 INPUT_H。

        不套 QGraphicsOpacityEffect——那会让输入框先画成一张图再贴上来，
        光标闪烁就跟着一起糊了。改高度是几何变化，文字始终按原件渲染。

        这里用 setFixedHeight 而不是 setMaximumHeight：AskField 自己定了
        setFixedHeight(INPUT_H)，最小高度也锁在 38，只改上限的话布局按最小高度算，
        框会稳稳地留在那儿——开场那个"正在加载"的窗就白收起来了。

        加载没结束之前一律不给它高度：那个窗只该有"正在加载"和进度环，
        摆一个能打字的框在那儿，像是模型已经就绪了。
        """
        print("[INPUT] 打字框出场")
        if not self._loading_done:
            self._input.setFixedHeight(0)
            self._input.hide()
            return
        self._input.show()
        if not self._cfg.get("animate input", True) or getattr(self, "_input_shown", False):
            self._input.setFixedHeight(INPUT_H)
            return
        self._input_shown = True
        prev = getattr(self, "_input_anim", None)
        if prev is not None:
            prev.stop()
        self._input.setFixedHeight(0)
        self._input_anim = Motion(
            self,
            lambda v: self._input.setFixedHeight(int(round(INPUT_H * v))),
            FADE_IN_MS,
            QEasingCurve.Type.OutCubic,
        ).start()

    def _start_loading(self):
        """加载阶段：淡入、圆环已经转起来了，剩下的活全丢进线程。

        托盘和模型都在这个线程里准备，跑完一起回调 finish_loading()。
        """
        self.tray_icon_path = self._write_tray_icon()
        print("[LOAD] 图标就位，加载线程启动")
        self._loader = LoadingThread(self)
        self._loader.done.connect(self.finish_loading)
        self._loader.progress.connect(self._on_load_progress)
        self._loader.start()

    def _on_load_progress(self, text):
        """加载阶段的状态字：解压进度就写在这行，加载完了就不再管它。"""
        if not text or self._loading_done:
            return
        self._label.setText(text)

    # ---------------- 配置跟着设置窗走 ----------------
    def _watch_config(self):
        """设置窗是另一个进程，改完这边不会收到通知，只能看文件有没有动。

        每 2 秒看一眼 mtime：改了就把外观、快捷键这些重新拾一遍。
        不这么做的话，"换完快捷键按新的没反应"会一直是个坑。
        """
        print("[CONFIG] 盯住配置文件")
        self._cfg_stamp = self._config_stamp()
        self._cfg_timer = QTimer(self)
        self._cfg_timer.setInterval(2000)
        self._cfg_timer.timeout.connect(self._poll_config)
        self._cfg_timer.start()

    @staticmethod
    def _config_stamp():
        try:
            return CONFIG_PATH.stat().st_mtime_ns
        except OSError:
            return 0

    def _poll_config(self):
        stamp = self._config_stamp()
        if stamp == self._cfg_stamp:
            return
        self._cfg_stamp = stamp
        print("[CONFIG] 设置窗改过，重新读一遍")
        fresh = load_config()
        theme_changed = fresh.get("theme") != self._cfg.get("theme") or (
            fresh.get("theme video") != self._cfg.get("theme video")
        )
        self._cfg.update(fresh)
        if theme_changed:
            self._orb.load_theme(self._cfg["theme"], self._cfg.get("theme video") or "")
        self._start_hotkeys()

    # ---------------- 快捷键 ----------------
    def _start_hotkeys(self):
        """把配置里的两个组合（唤出键、高级页那个）都注册上。

        配置改过了就整体重建一次——注册表是系统级的，改完不重注册等于没改。
        """
        print("[KEY] 注册快捷键")
        specs = {self._cfg.get("wake key") or "", self._cfg.get("hotkey") or ""}
        specs.discard("")
        if specs == set(self._hotkeys):
            return
        self._stop_hotkeys()
        for spec in sorted(specs):
            listener = HotkeyListener(self, spec)
            listener.fired.connect(self._on_hotkey)
            listener.failed.connect(self._on_hotkey_failed)
            listener.start()
            self._hotkeys[spec] = listener

    def _stop_hotkeys(self):
        print("[KEY] 停掉快捷键")
        for listener in self._hotkeys.values():
            listener.stop()
        for listener in self._hotkeys.values():
            listener.wait(800)  # 等旧线程真正 Unregister，否则新线程会撞"已被占用"
            if listener.isRunning():
                # 800ms 还没醒（极少见：卡在系统调用里），就摘掉父对象留给它自己走，
                # 不能让它跟着窗口一起被销毁——那就是 QThread 那句警告
                listener.setParent(None)
                if listener not in ORPHANS:
                    ORPHANS.append(listener)
        self._hotkeys.clear()

    def _on_hotkey(self):
        """按下快捷键：当作"叫了一声"——响一下、把窗口叫出来、下一句直接当问题。"""
        print("[KEY] 快捷键按下，把窗口叫出来")
        self._cancel_auto_hide()
        self._set_status("我在听…", COLOR_READY)
        self._ring.spin()
        self._answer.hide()
        if self._cfg.get("wake sound") and self._cfg.get("wake chime"):
            play_sound("wake.mp3")
        if self._ear is not None:
            self._ear.expect_command()
        self._show_from_tray()

    def _on_hotkey_failed(self, spec):
        """注册不上就别装作没事：把原因摆到窗口上，不然只会觉得"按了没反应"。"""
        print(f"[KEY] 注册失败 {spec}")
        self._label.setText(f"{spec} 注册不上 · 可能被别的程序占了")
        self._show_from_tray()

    # ---------------- 本地命令 ----------------
    def _run_local(self, text):
        """几个开口就能办的事，不走 AI。

        说"打开设置"想要的是那个窗口，不是一段怎么打开设置的说明——
        这类话必须当场执行，否则看着就像没反应。
        """
        print(f"[LOCAL] 本地指令 {text[:40]!r}")
        plain = text.replace(" ", "")
        if any(key in plain for key in ("打开设置", "设置界面", "设置窗口")):
            self._open_settings()
            self._reply("已打开设置")
            return True
        if any(key in plain for key in ("最小化", "藏起来", "隐藏窗口")):
            self._reply("好，需要我就按快捷键")
            QTimer.singleShot(500, self.hide)
            return True
        if any(key in plain for key in ("退出程序", "关掉程序", "退出极光")):
            self._reply("好，再见")
            QTimer.singleShot(600, self._quit)
            return True
        return self._run_surface(text)

    # ---------------- 表面化操控 ----------------
    # 高级页那个开关不开的话，下面这些一个都不执行：宁可当没听懂，
    # 也不要在没授权的时候替用户动键鼠。
    SURFACE_KEYS = {
        "回车": "enter",
        "确定": "enter",
        "空格": "space",
        "退格": "backspace",
        "删除": "delete",
        "取消": "esc",
        "退出键": "esc",
        "上": "up",
        "下": "down",
        "左": "left",
        "右": "right",
        "任务视图": "win-tab",
        "切屏": "alt-tab",
        "复制": "ctrl-c",
        "粘贴": "ctrl-v",
        "全选": "ctrl-a",
        "保存": "ctrl-s",
        "撤销": "ctrl-z",
        "刷新": "f5",
    }

    SURFACE_APPS = {
        "记事本": "notepad",
        "计算器": "calc",
        "画图": "mspaint",
        "任务管理器": "taskmgr",
        "资源管理器": "explorer",
        "控制面板": "control",
        "终端": "wt",
        "命令行": "cmd",
        "浏览器": "start chrome",
        "设置": "ms-settings:",
    }

    def _surface_on(self):
        """开关在高级页（surface control），另外工具总开关也得开着。"""
        print("[PERM] 看表面化操控开没开")
        return bool(self._cfg.get("tools enabled", True)) and bool(
            self._cfg.get("surface control", False)
        )

    def _run_surface(self, text):
        """把"按一下回车""锁屏""音量调到 40"这类话直接做成动作。

        全部落到 System32 那套库上，和 tools/surface.py 是同一份能力，
        只是语音这条路径不经过模型，听得懂就当场做。
        """
        print(f"[TOOL] 表面化操控 {text[:40]!r}")
        if not self._surface_on():
            return False
        plain = text.replace(" ", "")

        if any(key in plain for key in ("锁屏", "锁定电脑", "锁定屏幕")):
            self._act({"action": "lock"}, "已锁屏")
            return True
        if "静音" in plain:
            self._act({"action": "mute"}, "已静音")
            return True
        if "音量" in plain:
            number = re.search(r"\d{1,3}", plain)
            if number:
                level = max(0, min(100, int(number.group())))
                self._act({"action": "volume", "value": level}, f"音量调到 {level}")
                return True
        if "双击" in plain:
            self._act({"action": "click", "times": 2}, "已双击")
            return True
        if any(key in plain for key in ("点一下", "单击", "点击")):
            self._act({"action": "click"}, "已点击")
            return True
        if "滚轮" in plain or "往下滚" in plain or "往上滚" in plain:
            up = "上" in plain
            self._act(
                {"action": "scroll", "value": "up" if up else "down", "times": 3},
                "往上滚了 3 格" if up else "往下滚了 3 格",
            )
            return True
        for word, target in self.SURFACE_APPS.items():
            if f"打开{word}" in plain:
                self._act({"action": "open", "text": target}, f"已打开{word}")
                return True
        # 组合键先认：不然"按下 ctrl+s"会被当成按方向键"下"
        combo = re.search(r"(ctrl|alt|shift|win)\s*\+\s*([a-z0-9])", plain.lower())
        if combo:
            spec = f"{combo.group(1)}-{combo.group(2)}"
            self._act({"action": "press", "keys": spec}, f"已按下 {spec}")
            return True
        pressed = re.search(r"(?:帮我|请)?按(?:一下)?([^\s]{1,4})$", plain)
        if pressed and pressed.group(1) in self.SURFACE_KEYS:
            word = pressed.group(1)
            self._act({"action": "press", "keys": self.SURFACE_KEYS[word]}, f"已按下 {word}")
            return True
        return False

    def _act(self, args, message):
        """执行一个表面动作：后台线程跑，别让按键的 sleep 卡住界面。"""
        print("[TOOL] 准备执行一个动作")
        tool = self._tool("surface")
        if tool is None:
            self._reply("表面化操控没加载起来 · 看 API-Engines/tools/surface.py")
            return

        def work():
            print("[操控]", args, "→", tool.run(**args))

        threading.Thread(target=work, daemon=True).start()
        self._reply(message)

    def _tool(self, name):
        """按名字拿 tools 里的工具，第一次用时才去加载。"""
        print(f"[TOOL] 装载工具 {name}")
        try:
            if self._registry is None:
                self._registry = load_module(
                    APP_DIR / "API-Engines" / "tools" / "registry.py", "ae_tools"
                )
            for item in self._registry.tools():
                if item["name"] == name:
                    return item["module"]
        except Exception as exc:
            print("[工具] 加载失败：", exc)
        return None

    def _reply(self, text):
        """本地命令的即时回执：贴到回答卡上，和 AI 的回答共用同一个位置。"""
        print("[UI] 回一句给界面")
        self._set_status(self._cfg["loaded label"], COLOR_READY)
        self._ring.complete()
        self._answer.setText(text)
        self._answer.show()
        self._arm_auto_hide(text)

    # ---------------- 语音 ----------------
    def _start_voice(self):
        """挂上耳朵：音量喂给圆，听到唤醒词响一声，听到整句就交给 AI。

        耳朵自己的线程负责任何事，回调只 emit 信号——跨线程直接碰控件会崩。
        """
        print("[VOICE] 开始语音监听")
        try:
            self._asker = load_module(VOICE_DIR / "ask.py", "ae_voice_ask")
            listen = load_module(VOICE_DIR / "listen.py", "ae_voice_listen")
        except Exception as exc:
            print("[语音] 模块加载失败：", exc)
            return
        self._listen = listen  # 退出时要拿它清理解压出来的模型

        self._ear = listen.Ear(
            on_level=self.voice_level.emit,
            on_woke=self.voice_woke.emit,
            on_heard=self.voice_heard.emit,
            on_status=self.voice_status.emit,
            on_unclear=self.voice_unclear.emit,
        )
        self._ear.start()

    def _on_level(self, value):
        self._orb.set_level(value)

    def _on_voice_status(self, text):
        print("[语音]", text)
        if text.startswith("语音模型没下载"):
            self._label.setText("语音模型没下载 · 见 assets/models/ 目录")

    def _on_unclear(self):
        """在等指令却一个字没解出来：响一声 unclear，提醒再说一遍。"""
        print("[VOICE] 没听清")
        play_sound("unclear.mp3")
        self._cancel_auto_hide()
        self._set_status("没听清 · 再说一遍", COLOR_WARN)
        self._ring.spin()
        self._answer.hide()

    def _on_woke(self):
        """听见「你好极光」：响一声，把窗口叫出来，然后等那一句。"""
        print("[WAKE] 听到唤醒词")
        if self._cfg.get("wake sound") and self._cfg.get("wake chime"):
            play_sound("wake.mp3")
        self._cancel_auto_hide()
        self._set_status("我在听…", COLOR_READY)
        self._ring.spin()  # 一圈光转起来，比四个字更能说明"我在听"
        self._answer.hide()
        if self._cfg.get("wake popup"):
            self._show_from_tray()

    def _on_heard(self, text):
        """一句话转成文字了：先看是不是本地命令，剩下的才丢给引擎。"""
        print(f"[VOICE] 听到一句 {text[:40]!r}")
        self._ask(text)

    def _send_typed(self):
        """打字框里按了 Enter：和说出来的话走同一条路。"""
        print(f"[INPUT] 打字发送 {self._input.text()[:40]!r}")
        text = self._input.text().strip()
        if not text:
            return
        self._input.clear()
        self._ask(text)

    def _ask(self, text):
        """语音和打字共用的入口：显示听到了什么，再决定当场做还是问 AI。"""
        print(f"[AI] 收到问题 {text[:40]!r}")
        text = (text or "").strip()
        if not text:
            return
        self._cancel_auto_hide()
        self._stop_speech()  # 新问题来了，上一句别念了
        self._label.setText(f"「{text}」")
        print(f"[UI] 收到一句：{text[:60]}")
        if self._run_local(text):
            return
        if self._ask_thread is not None and self._ask_thread.isRunning():
            print("[AI] 上一句还没回来，这次先不排")
            self._set_status("上一句还在算 · 稍等", COLOR_WARN)
            self._ring.spin()
            return
        self._start_thinking()
        print("[AI] 交给模型，转圈等回答")
        self._ask_thread = AskThread(self, self._asker, text)
        self._ask_thread.done.connect(self.answer_ready.emit)
        self._ask_thread.start()

    def _start_thinking(self):
        """交给 AI 之后的第一帧：立刻换成"正在思考…"，圆环重新转起来。

        这一步不能等回答——等的那几十秒里窗口要是还写着"加载完成"，
        看着就像按下去没反应。
        """
        print("[UI] 显示正在思考")
        self._set_status("正在思考…", COLOR_DIM)
        self._answer.hide()
        self._ring.spin()
        self.update()

    def _set_status(self, text, color=COLOR_DIM):
        """状态行统一改法：字和色一起换，免得哪次忘了把绿改回来。"""
        print(f"[UI] 状态字 {text}")
        self._label.setText(text)
        self._label.setStyleSheet("color:" + color + f";font-size:{STATUS_PT}pt;")

    def _show_answer(self, text):
        """答完：把回答铺在下边，圆环补成整圈，然后按字数留一会儿再收窗口。

        结束不响音效——话已经说完了，别再吵一下。
        """
        print(f"[UI] 显示回答 {len(text)} 字")
        body = (text or "").strip() or "（没有回答）"
        if self._quitting:
            return  # 已经在退了，迟到的回答别再往界面上贴
        self._answer.setText(body)
        self._answer.show()
        self._ring.complete()
        print(f"[AI] 回答落地，{len(body)} 字")
        self._set_status(self._cfg["loaded label"], COLOR_READY)
        self._arm_auto_hide(body)
        self._speak(body)

    # ---------------- 朗读 ----------------
    def _tts_module(self):
        """朗读模块第一次用到时才装：没配朗读的人连 import 都省了。"""
        print("[TTS] 装载朗读模块")
        if self._tts is None:
            try:
                self._tts = load_module(VOICE_DIR / "tts.py", "ae_tts")
            except Exception as exc:
                print("[朗读] 装不上 tts 模块：", exc)
        return self._tts

    def _stop_speech(self):
        """打断上一句：系统嗓子就掐进程，Edge 就停播放并删掉临时 mp3。"""
        print("[TTS] 停止朗读")
        if self._speech_proc is not None:
            try:
                self._speech_proc.terminate()
            except Exception:
                pass
            self._speech_proc = None
        try:
            self._voice_player.stop()
        except Exception:
            pass
        self._release_speech_file()

    def _speak(self, text):
        """答完念一遍。引擎和音色在高级操作里选，这里每句现读配置。"""
        print(f"[TTS] 准备朗读 {len(text)} 字")
        if not self._cfg.get("auto speak", True):
            print("[TTS] auto speak off, skip")
            return  # 自动朗读没开，就安静着
        mod = self._tts_module()
        if mod is None:
            return
        name = mod.engine(self._cfg)
        if name == "关闭":
            print("[TTS] engine is off, skip")
            return
        body = mod.clean(text)
        if not body:
            return
        print(f"[TTS] speaking {len(body)} chars via {name}")
        self._stop_speech()
        self._speech_text = body
        if name == "Edge TTS":
            self._speech = SpeechThread(self, mod, body, mod.edge_voice(self._cfg))
            self._speech.ready.connect(self._play_speech)
            self._speech.failed.connect(self._speech_fallback)
            self._speech.start()
            return
        voice = str(self._cfg.get("tts voice") or "")
        self._speech_proc = mod.speak_system(body, voice)

    def _play_speech(self, path):
        """Edge 合成好了：交给播放器，播完在状态回调里删文件。"""
        print(f"[TTS] 播放音频 {path}")
        if not path:
            return
        self._speech_file = path
        self._voice_player.setSource(QUrl.fromLocalFile(path))
        self._voice_player.play()
        print("[朗读] 念一句（Edge）")

    def _speech_fallback(self, why):
        """线上嗓子不响（断网、没装包）就退回系统自带，别让人以为坏了。"""
        print("[朗读] Edge 没播成，改用系统嗓子：", why)
        mod = self._tts_module()
        if mod is None or not self._speech_text:
            return
        self._speech_proc = mod.speak_system(
            self._speech_text, str(self._cfg.get("tts voice") or "")
        )

    def _on_speech_status(self, status):
        if status != QMediaPlayer.MediaStatus.EndOfMedia:
            return
        self._voice_player.stop()
        self._release_speech_file()

    def _release_speech_file(self):
        """播完把临时 mp3 删掉：播放器还捏着句柄，先松手再删。"""
        print("[TTS] 释放音频文件")
        try:
            self._voice_player.setSource(QUrl())
        except Exception:
            pass
        if not self._speech_file:
            return
        for _ in range(5):
            try:
                os.remove(self._speech_file)
                self._speech_file = ""
                return
            except OSError:
                time.sleep(0.1)  # 句柄还没放，等一下
        self._speech_file = ""

    # ---------------- 答完自动收窗口 ----------------
    def _cancel_auto_hide(self):
        print("[UI] 取消自动收起")
        if self._hide_timer.isActive():
            self._hide_timer.stop()

    def _arm_auto_hide(self, text):
        """按字数排一个"多久之后收起来"的表。

        短答案两秒多就够，长答案按每字 45ms 往上加，最多 12 秒。
        只有打字框里有字才不排——那是在写下一句。
        鼠标停在窗口上不拦：光标常常就停在窗口中间，一拦就永远收不起来了。
        """
        print("[UI] 自动收起计时开始")
        self._hide_timer.stop()  # 重排就静默掐掉上一段，别在日志里喊"取消"
        if not self._cfg.get("auto hide after answer", True):
            print("[UI] auto hide is off in settings, stay")
            return
        if not self._cfg.get("stay in tray", True):
            print("[UI] not staying in tray, no auto hide")
            return  # 不常驻的配置根本就不会藏，别排这个表
        if not self.isVisible():
            print("[UI] window not visible, no auto hide")
            return
        if self._input.text().strip():
            print("[UI] typing in progress, hold the window")
            return
        ms = ANSWER_BASE_MS + len(text) * ANSWER_PER_CHAR_MS
        span = int(min(ANSWER_MAX_MS, ms))
        self._hide_timer.start(span)
        print(f"[UI] auto hide in {span} ms")

    def _auto_hide(self):
        """到点了：真要收的话先淡出去。正在打下一句就再等等。"""
        print("[UI] 自动收起窗口")
        if self._input.text().strip():
            print("[UI] still typing, re-arm")
            self._arm_auto_hide(self._answer.text())
            return
        if self._ask_thread is not None and self._ask_thread.isRunning():
            print("[UI] another question is running, let it re-arm")
            return  # 又问了新的一句，交给那次回答重新排表
        self._fade_out_and_hide()

    def enterEvent(self, event):
        """鼠标进来不拦收窗口：光标常常就停在窗口上，一进来就取消等于永远不收起。"""
        print("[UI] 鼠标进入窗口")
        super().enterEvent(event)

    def leaveEvent(self, event):
        """鼠标走了：回答还在屏幕上、表又没在走，就重新开始数。"""
        print("[UI] 鼠标离开窗口")
        if self._answer.isVisible() and not self._hide_timer.isActive():
            self._arm_auto_hide(self._answer.text())
        super().leaveEvent(event)

    # ---------------- 对外接缝 ----------------
    def finish_loading(self, ok=True, tray_ok=True):
        """加载结束：圆环补成整圈停住，成功转绿、失败转琥珀色。"""
        print("[LOAD] 加载完成，界面收尾")
        if self._loading_done:
            return
        self._loading_done = True
        self._tray_ready = tray_ok
        self._ring.complete()
        print(f"[LOAD] 界面收尾：模型{'ok' if ok else '失败'}，托盘{'ok' if tray_ok else '失败'}")

        # 加载完了才把打字框放出来；窗口这时可能马上就收进托盘，
        # 那么下次唤出时 _show_from_tray() 会再摆一次，不用在这儿抢。
        if self.isVisible():
            self._reveal_input()
        if ok:
            self._label.setText(self._cfg["loaded label"])
            color = COLOR_READY
        else:
            self._label.setText("加载失败 · 检查 ollama 是否在运行")
            color = COLOR_WARN
        self._label.setStyleSheet("color:" + color + f";font-size:{STATUS_PT}pt;")

        if self._cfg["start with Settings"]:
            self._open_settings()

        # 藏起来而不是关掉：hide() 不触发 quitOnLastWindowClosed，
        # 进程和模型都留在后台，靠托盘唤回来。
        self._hide_when_ready()

    def _open_settings(self):
        """按配置拉起设置窗口：独立进程，不挡主窗口，也不受主程序退出影响。"""
        print("[SETTINGS] 打开设置窗")
        if not SETTINGS_PATH.exists():
            print("[设置] 还没建 AuroraEcho-Settings.py，跳过")
            return

        # 用 pythonw 启动，否则会跟着弹一个黑色控制台
        exe = Path(sys.executable).with_name("pythonw.exe")
        subprocess.Popen([str(exe if exe.exists() else sys.executable), str(SETTINGS_PATH)])
        print("[设置] 已打开", SETTINGS_PATH.name)

    def _open_logs(self):
        """日志在哪：logs 目录直接用资源管理器打开，省得用户翻目录。"""
        print("[LOG] 打开日志目录")
        target = APP_DIR / "logs"
        try:
            target.mkdir(parents=True, exist_ok=True)
            os.startfile(str(target))
            print("[日志] 已打开", target)
        except Exception as exc:
            print("[日志] 打不开目录：", exc)

    # ---------------- 系统托盘 ----------------
    def _write_tray_icon(self):
        """OnSystemTray 的 icon 参数只收图片路径，所以先落一张 PNG。"""
        print("[TRAY] 写托盘图标文件")
        path = Path(tempfile.gettempdir()) / "AuroraEcho-tray.png"
        make_tray_pixmap().save(str(path), "PNG")
        return str(path)

    def _hide_when_ready(self):
        """加载完 + 托盘起来了，两件都齐了才收窗口——藏早了就没入口叫回来。"""
        print("[UI] 准备收起窗口")
        if not self._loading_done:
            return

        # 不常驻：加载完该开的都开了，直接走退出流程（会顺带 ollama stop）
        if not self._cfg["stay in tray"]:
            print("[常驻] 配置为不常驻后台，加载完直接退出")
            QTimer.singleShot(HIDE_DELAY_MS, self._quit)
            return

        if self._tray_ready and not self._hidden:
            self._hidden = True
            QTimer.singleShot(HIDE_DELAY_MS, self._fade_out_and_hide)
        elif not self._tray_ready:
            print("[托盘] 不可用，窗口保持显示，可以直接关掉")

    def _fade_out_and_hide(self):
        """先淡到全透明再 hide，不然窗口是"啪"一下消失的，很突。"""
        print("[ANIM] 淡出并隐藏")
        self._cancel_auto_hide()
        if not self.isVisible():
            self.hide()
            return
        if not self._cfg["start animation"]:
            self.hide()
            return
        self._animate_opacity(self.windowOpacity(), 0.0, FADE_OUT_MS, self.hide)

    def _show_from_tray(self):
        """从托盘唤回来：从全透明淡到 REST_OPACITY，而不是直接跳出来。"""
        print("[UI] 从托盘叫回来")
        self._reload_theme()
        self._cancel_auto_hide()
        self._reveal_input()
        if not self._cfg["start animation"]:
            self.setWindowOpacity(REST_OPACITY)
            self.show()
            self.raise_()
            self.activateWindow()
            self._input.setFocus()
            return

        self.setWindowOpacity(0.0)
        self.show()
        self.raise_()
        self.activateWindow()
        self._input.setFocus()  # 叫出来就能直接打字，不用先点一下框
        self._animate_opacity(0.0, REST_OPACITY, FADE_MS)

    def _reload_theme(self):
        """设置窗里换的主题，下次叫出来就生效：重读一次配置，只认外观那两个键。"""
        print("[CONFIG] 重读主题与快捷键")
        fresh = load_config()
        self._cfg["theme"] = fresh.get("theme", "默认")
        self._cfg["theme video"] = fresh.get("theme video", "")
        self._cfg["wake key"] = fresh.get("wake key", "")
        self._cfg["hotkey"] = fresh.get("hotkey", "")
        self._orb.load_theme(self._cfg["theme"], self._cfg["theme video"])
        self._start_hotkeys()  # 设置里改了组合，下次叫出来就按新的来

    def closeEvent(self, event):
        """右上角 × 也要收尾：先让引擎停手，再关麦克风。

        快捷键线程也得一起收：它们是 QThread，窗口一销毁它们还在等按键，
        Qt 就会在控制台甩一句 "QThread: Destroyed while thread is still running"。
        """
        print("[UI] 主窗口关闭")
        self._quitting = True
        self._close_asker()  # 这一步要在摘问答线程之前：先让那句自己回来
        self._stop_voice()
        self._stop_hotkeys()
        self._detach_ask()
        self._detach_loader()
        super().closeEvent(event)

    def _close_asker(self):
        """通知语音层"要退了"：正在算的那句提前返回，占着的 REPL 也一起收掉。"""
        print("[AI] 收掉问答线程")
        asker = self._asker
        if asker is None or not hasattr(asker, "close"):
            return
        try:
            asker.close()
        except Exception as exc:
            print("[引擎] 收尾失败：", exc)

    def _stop_voice(self):
        print("[VOICE] 停掉语音监听")
        if self._ear is not None:
            self._ear.stop()  # 先放开麦克风，别让监听线程拖着进程
            self._ear.wait(1.2)  # 等它退出循环：它可能正卡在那 0.2 秒的一次 read 里

    def _detach_ask(self):
        """还在算的那句问答：把线程从窗口身上摘下来，别跟着窗口一起销毁。

        QThread 对象被 Python 回收时如果线程还在跑，Qt 就打印
        "QThread: Destroyed while thread '' is still running"。
        摘掉父对象、留个引用，让它自己跑完——反正马上就退出了。
        """
        print("[THREAD] 摘掉问答线程")
        thread = self._ask_thread
        if thread is not None and thread.isRunning() and thread not in ORPHANS:
            thread.setParent(None)
            ORPHANS.append(thread)

    def _detach_loader(self):
        """加载线程还在跑（托盘、模型预热可能要几十秒）就先把它摘下来。

        和 _detach_ask 一个道理：只是摘父对象、留引用，让它自己跑完，
        不要在窗口析构时把还活着的 QThread 一起带走。
        """
        print("[THREAD] 摘掉加载线程")
        thread = getattr(self, "_loader", None)
        if thread is not None and thread.isRunning() and thread not in ORPHANS:
            thread.setParent(None)
            ORPHANS.append(thread)

    def _quit(self):
        """走正常退出路径：淡出后退出，app.exec() 返回后 main() 会收尾并 ollama stop。"""
        self._quitting = True
        print("[APP] 开始退出：先停朗读、语音、快捷键，再收引擎")
        self._stop_speech()  # 别让嗓子跟着程序一起卡在那儿
        self._close_asker()
        self._stop_voice()
        self._stop_hotkeys()
        self._detach_ask()
        self._detach_loader()
        self._tray_ready = False
        app = QApplication.instance()
        if self.isVisible() and self._cfg["start animation"]:
            self._animate_opacity(self.windowOpacity(), 0.0, FADE_OUT_MS, app.quit)
        else:
            app.quit()

    # ---------------- 绘制 ----------------
    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        body = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(body, CORNER, CORNER)

        # 底色：深海军蓝斜向渐变
        fill = QLinearGradient(body.topLeft(), body.bottomRight())
        fill.setColorAt(0.0, QColor("#0A0F1E"))
        fill.setColorAt(0.55, QColor("#0E1526"))
        fill.setColorAt(1.0, QColor("#121A2E"))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(fill)
        painter.drawPath(path)

        # 左上角极光晕，必须裁到圆角内，否则会溢成方块
        painter.setClipPath(path)
        glow = QRadialGradient(body.topLeft() + QPointF(150, 40), 340)
        glow.setColorAt(0.0, QColor(124, 247, 208, 46))
        glow.setColorAt(0.45, QColor(91, 209, 255, 18))
        glow.setColorAt(1.0, QColor(91, 209, 255, 0))
        painter.setBrush(glow)
        painter.drawRect(body)
        painter.setClipping(False)

        # 描边
        edge = QLinearGradient(body.topLeft(), body.bottomRight())
        edge.setColorAt(0.0, QColor(124, 247, 208, 120))
        edge.setColorAt(0.5, QColor(91, 209, 255, 60))
        edge.setColorAt(1.0, QColor(158, 140, 255, 90))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(edge, 1.2))
        painter.drawPath(path)
        painter.end()

    # ---------------- 无边框拖动 / 快捷键 ----------------
    def mousePressEvent(self, event):
        print("[UI] 按下窗口")
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_origin = (
                event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            )
            event.accept()

    def mouseMoveEvent(self, event):
        if self._drag_origin is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_origin)
            event.accept()

    def mouseReleaseEvent(self, _event):
        print("[UI] 松开窗口")
        self._drag_origin = None

    def keyPressEvent(self, event):
        print("[INPUT] 窗口按键")
        if event.key() == Qt.Key.Key_Escape:
            # 只有打字框空着才会轮到这儿：Esc 是"收起来"，不是"关程序"。
            # 直接 close() 会把麦克风和正在算的那句一起收掉，叫回来又要重新加载。
            self._fade_out_and_hide()
        else:
            super().keyPressEvent(event)

    def _center_on_screen(self):
        print("[UI] 窗口居中")
        screen = QApplication.primaryScreen()
        if screen is None:
            return
        self.move(screen.availableGeometry().center() - self.rect().center())


def unload_model():
    """只有退出时才把模型从显存里撤掉。

    问答过程中一律 keep_alive=-1：一问一放的话，下一句又得等它重新装进显存，
    那十几秒就是"怎么又问一次还要等"。真正卸下放在这里，程序走完才发。

    优先走接口而不是 ollama 命令：这台机器的 ollama.exe 根本不在 PATH 里，
    以前每次都只能打印一句"释放失败"，模型其实一直挂着。
    """
    cfg = load_config()
    if not str(cfg.get("ai provider") or "").startswith("Ollama"):
        return  # 用云端的时候本地根本没有模型占着显存

    model = str(cfg.get("model") or MODEL)
    print(f"[MODEL] unloading {model}")
    url = str(cfg.get("api url") or "http://127.0.0.1:11434").rstrip("/") + "/api/generate"
    try:
        body = json.dumps({"model": model, "keep_alive": 0}).encode("utf-8")
        request = urllib.request.Request(
            url, data=body, headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(request, timeout=5) as resp:
            resp.read()
        print(f"[MODEL] unloaded {model}")
        return
    except Exception as exc:
        print(f"[MODEL] endpoint unavailable: {type(exc).__name__} {exc}")

    try:  # 接口不通再退回命令行，装没装进 PATH 看运气
        result = subprocess.run(
            ["ollama", "stop", model],
            timeout=10,
            capture_output=True,
            creationflags=subprocess.CREATE_NO_WINDOW,  # 别闪一个黑框
        )
        if result.returncode == 0:
            print(f"[MODEL] ollama stop {model}")
        else:
            print("[MODEL] stop failed: " + result.stderr.decode("utf-8", "replace").strip())
    except Exception as exc:
        print(f"[MODEL] stop failed: {type(exc).__name__} {exc}")


def purge_cache():
    """退出时清掉 __pycache__：根目录和 API-Engines 里那些 .pyc 是运行时产物，
    留着只会让目录变脏、打包时还得一个个排除。"""
    count = 0
    for path in APP_DIR.rglob("__pycache__"):
        if path.is_dir():
            shutil.rmtree(path, ignore_errors=True)
            count += 1
    if count:
        print(f"[CLEAN] removed {count} __pycache__ dirs")


def purge_model_cache(window=None):
    """退出时删掉解压出来的 228MB onnx：仓库里有两卷分卷，下次启动自动重解。

    只删大小对得上的那份，用户自己换过模型就不动。删不掉（还锁着）也只是留着，
    下次启动直接命中，不影响使用。
    """
    print("[CLEAN] 清理解压出来的模型")
    listener = getattr(window, "_listen", None) if window is not None else None
    if listener is None:
        try:
            listener = load_module(VOICE_DIR / "listen.py", "ae_voice_listen")
        except Exception as exc:
            print("[清理] 语音模块不可用，跳过模型清理：", exc)
            return
    try:
        listener.purge_model()
    except Exception as exc:
        print("[清理] 模型清理失败：", exc)


def main() -> int:
    # 控制台永远排成 [时间] [类型]/事情；开没开调试日志只决定要不要再落一份进 logs/
    try:
        load_module(APP_DIR / "API-Engines" / "logbook.py", "ae_logbook").setup("AuroraEcho")
    except Exception as exc:
        print("[日志] 初始化失败：", exc)

    print(f"[APP] AuroraEcho 启动，Python {sys.version.split()[0]}")
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setFont(QFont("Microsoft YaHei UI", 10))

    window = AuroraEchoWindow()
    # 配置说不显示窗口，就别弹了，托盘照常在后台准备
    if window._cfg["start with window"]:
        print("[UI] 显示主窗口")
        window.show()
    else:
        print("[UI] 配置为不显示窗口，只在托盘里等")
    code = app.exec()

    print(f"[APP] 事件循环结束，返回码 {code}")
    # 窗口关了但加载线程还在跑的话，等它一下，别让请求半路被砍
    if window._loader.isRunning():
        print("[APP] 加载线程还在跑，等最多 3 秒")
        window._loader.wait(3000)
    window._detach_loader()  # 三秒还没完（模型预热慢）就先摘下来，别让它跟着退出被销毁
    # 常驻的本地引擎壳子先收掉，再卸模型——顺序反了会把正在跑的那句一起砍掉
    if window._asker is not None:
        try:
            window._asker.close()
        except Exception as exc:
            print("[引擎] 收尾失败：", exc)
    unload_model()
    purge_model_cache(window)
    purge_cache()
    print("[APP] 收尾完毕")
    return code


if __name__ == "__main__":
    sys.exit(main())
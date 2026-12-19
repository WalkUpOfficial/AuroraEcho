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

# 自带的 System32 库放在 assets/include 里，跟着仓库走，不必装到 Python 目录下
_INCLUDE = Path(__file__).resolve().parent / "assets" / "include"
if _INCLUDE.is_dir() and str(_INCLUDE) not in sys.path:
    sys.path.insert(0, str(_INCLUDE))

import System32
import os

from PyQt6.QtCore import (
    QEasingCurve,
    QElapsedTimer,
    QLockFile,
    QObject,
    QPoint,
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
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

# ---------------- 可调常量 ----------------
# ---------------- 可调常量：全部来自 config/params.json 的 AuroraEcho 节 ----------------
import sys as _sys
_sys.path.insert(0, str(Path(__file__).resolve().parent))  # 从别处启动也能找到 conf.py
import conf as _conf
# ---- 以下是 config/params.json 的默认值；conf.apply 会用那里的真实内容覆盖
# 只给静态检查和「配置丢了」兜底，改数值请改 config/params.json。
ANIM_HZ = 240
ANIM_TICK_MS = 5
OPACITY_TICK_MS = 10  # 透明度动画自己慢一点：改窗口 alpha 要整窗重合成
ANSWER_BASE_MS = 2400
ANSWER_MAX_MS = 12000
ANSWER_TAIL_MS = 900
ANSWER_PER_CHAR_MS = 45
ANSWER_PT = 10  # 小窗答案字号；外观页能直接改，这里只是默认值
ANSWER_PT_MIN = 8
ANSWER_PT_MAX = 28
ANSWER_PAD = 12  # 小窗答案框左右内边距
ANSWER_PAD_Y = 8  # 上下内边距，比左右窄一点，四行字正好不挤
ANSWER_MIN_H = 46  # 再矮就只剩一行，撑开到这个高度起
ANSWER_MAX_H = 170  # 撑到这么高就不长了，多的部分出滚动条
BACKDROP = '渐变'  # 窗口背景：渐变 / 纯色 / 图片 / 透明 / 毛玻璃
BACKDROP_COLOR = '#0A0F1E'
BACKDROP_DIM = 35  # 图片、透明、毛玻璃那层暗底：0 全透，90 几乎全黑
BACKDROP_IMAGE = ''
BACKDROP_AURORA = 0.5  # 左上那团极光的浓度
BACKDROP_MODES = ('渐变', '纯色', '图片', '透明', '毛玻璃')
BOARD_OPACITY = 0.5
BOARD_FADE_MS = 180
BOARD_EXPAND_MS = 560
BOARD_SETTLE_MS = 220
BOARD_COLLAPSE_MS = 320
BOARD_TICK_MS = 8  # 一帧 8ms（125 帧/秒）：单帧绘制要 4~6ms，再快就只能丢帧，看着才卡
BOARD_W_RATIO = 1.0
BOARD_H_RATIO = 1.0
BOARD_MAX_W = 0
BOARD_MAX_H = 0
BOARD_TEXT_MAX_W = 0  # 0 = 不封顶，正文栏吃满整屏；填像素值才收窄
BOARD_SIDE_MS = 64  # 正文栏离屏幕左右各留多少
BOARD_GAP_MS = 22  # 标题与正文之间、正文与按钮之间各留多少
BOARD_BOTTOM_MS = 36  # 按钮离屏幕底边的距离
BOARD_TITLE_PT = 36
BOARD_TITLE_SPACING = 12.0
BOARD_BODY_PT = 15  # 正文栏铺满整屏了，字号跟着抬一档，不然大片空白
BOARD_BTN_H = 34
BOARD_BTN_W = 104
LONG_ANSWER_CHARS = 180
COLOR_DIM = '#8FA0BC'
COLOR_READY = '#7CF7D0'
COLOR_TEXT = '#E6EEFF'
COLOR_WARN = '#F0B36B'
CORNER = 20
ENTRANCE_SCALE = 0.96
FADE_IN_MS = 420
FADE_MS = 600
FADE_OUT_MS = 320
GREEN_CORE = QColor('#4AE38A')
HIDE_DELAY_MS = 500
INPUT_H = 38
LOADING_OPACITY = 0.5
MODEL = 'qwen3:8b'
ORB_BLADES = 14
ORB_CORE = 0.26
ORB_HALO = 1.16
ORB_LEVEL_TAU = 0.16
VIDEO_WIDTH = 800
VIDEO_FPS = 24
VIDEO_FRAME_GAP_MS = 33
VIDEO_CRF = 30
VIDEO_MAX_PIXELS = 1300000
ORB_TICK_MS = 10
PEACH_CORE = QColor('#FFD8E3')
REST_OPACITY = 1.0
SPEECH_POLL_MS = 120
START_HOLD_MS = 1000
STATUS_PT = 13
WARM_PROMPT = '你好！请说中文！'
SPEECH_WARM_MS = 5000
WAVE_CORE = QColor('#96E9FF')
WINDOW_HEIGHT = 500
WINDOW_WIDTH = 800

_conf.apply(globals(), "AuroraEcho")
# 出场时从 96% 长到 100%，像 Windows 开窗那一下；只在这一段里缩放，之后不再动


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

# 用户设置的默认值：整张表在 config/settings.defaults.json，代码里不再抄一份
DEFAULT_CONFIG = _conf.defaults()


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


# ---------------- 外观那个圆 ----------------


# ---------------- 动画驱动 ----------------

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

    def __init__(self, parent, on_frame, duration, curve=QEasingCurve.Type.Linear, on_done=None, tick_ms=None):
        super().__init__(parent)
        self._on_frame = on_frame
        self._on_done = on_done
        self._duration = max(1, int(duration))
        self._curve = curve if isinstance(curve, QEasingCurve) else QEasingCurve(curve)
        self._clock = QElapsedTimer()
        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.setInterval(int(tick_ms or ANIM_TICK_MS))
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


_I18N = None


def _theme_label(name):
    """主题名按界面语言显示：日志里要英文，配置里存的是中文名。"""
    global _I18N
    try:
        if _I18N is None:
            _I18N = load_module(APP_DIR / "API-Engines" / "i18n.py", "ae_i18n")
        return _I18N.ui(name)
    except Exception:
        return name


VIDEO_CACHE = APP_DIR / "config" / "video-cache"


def video_info(path):
    """用 av 读一眼视频参数；没装 av 或读不出来就返回 None，不算错。"""
    try:
        import av
    except Exception:
        print("[THEME] 没装 av，读不了视频参数")
        return None
    try:
        with av.open(str(path)) as box:
            stream = box.streams.video[0]
            fps = float(stream.average_rate or 0) or 0.0
            return stream.codec_context.width, stream.codec_context.height, fps
    except Exception as exc:
        print(f"[THEME] 读视频参数失败：{type(exc).__name__} {exc}")
        return None


def build_proxy(path):
    """把大视频压成小样：4K/240fps 直接塞给播放器，整台机器都会被拖住。

    只解到 VIDEO_FPS 帧、缩到 VIDEO_WIDTH 宽，压进 config/video-cache/。
    小样按「文件名 + 大小 + 修改时间」命名，换片自然换名，旧的自然失效。
    """
    import av

    src = Path(path)
    stamp = src.stat()
    VIDEO_CACHE.mkdir(parents=True, exist_ok=True)
    out = VIDEO_CACHE / f"{src.stem}-{stamp.st_size}-{int(stamp.st_mtime)}.mp4"
    if out.exists() and out.stat().st_size > 0:
        print(f"[THEME] 命中小样 {out.name}")
        return out

    print(f"[THEME] 开始压小样 {src.name}")
    with av.open(str(src)) as box, av.open(str(out), "w") as dst:
        vin = box.streams.video[0] 
        w, h = vin.codec_context.width, vin.codec_context.height
        scale = min(1.0, VIDEO_WIDTH / max(1, w))
        tw, th = max(2, int(w * scale) // 2 * 2), max(2, int(h * scale) // 2 * 2)
        rate = float(vin.average_rate or VIDEO_FPS) or float(VIDEO_FPS)
        step = max(1, int(round(rate / VIDEO_FPS)))
        vout = dst.add_stream("libx264", rate=VIDEO_FPS)
        vout.width, vout.height = tw, th
        vout.pix_fmt = "yuv420p"
        vout.options = {"crf": str(VIDEO_CRF), "preset": "veryfast"}
        for i, frame in enumerate(box.decode(vin)):
            if i % step:
                continue
            for packet in vout.encode(frame.reformat(width=tw, height=th)):
                dst.mux(packet)
        for packet in vout.encode():
            dst.mux(packet)
    print(f"[THEME] 小样好了 {out.name} {out.stat().st_size} 字节")
    return out


class VideoThread(QThread):
    """压小样放后台：4K 十几秒的片子要在界面线程里压，窗口会假死。"""

    ready = pyqtSignal(str)
    failed = pyqtSignal(str)

    def __init__(self, path, parent=None):
        super().__init__(parent)
        self._path = path

    def run(self):
        try:
            print(f"[THEME] 后台压小样 {Path(self._path).name}")
            out = build_proxy(self._path)
            self.ready.emit(str(out) if out else "")
        except Exception as exc:
            print(f"[THEME] 压小样失败：{type(exc).__name__} {exc}")
            self.failed.emit(str(exc))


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
        self._frame_at = 0.0  # 上一帧转成图片的时刻，用来限帧
        self._video_thread = None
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
        else:
            self._video_stop()
            self._video_note = ""
        self.update()

    def _video_stop(self):
        """停掉手上的播放器并放掉：不这么做，切一次主题就多一个解码器在抢 CPU。"""
        if self._player is not None:
            print("[THEME] 停掉上一个背景视频")
            try:
                self._player.stop()
            except Exception:
                pass
            try:
                self._player.setVideoSink(None)
            except Exception:
                pass
            self._player.deleteLater()
            self._player = None
        self._frame = None

    def _load_video(self, path):
        """视频只当背景，不吃声音；文件没了、机器带不动就退回一张提示卡。"""
        print(f"[THEME] 加载背景视频 {path}")
        self._video_stop()
        if not path:
            self._video_note = "还没选视频：设置 → 外观 → 选择视频"
            return
        if not Path(path).exists():
            self._video_note = "视频文件找不到了"
            return
        self._video_note = ""

        info = video_info(path)
        if info is not None:
            w, h, fps = info
            heavy = w * h > VIDEO_MAX_PIXELS or fps > VIDEO_FPS + 6
        else:
            # 读不出参数（没装 av）：按体积粗判，太大就先压再播
            heavy = Path(path).stat().st_size > 12 * 1024 * 1024
        print(f"[THEME] 视频参数 {info}, 需要压小样={heavy}")

        if not heavy:
            self._play_video(path)
            return

        self._video_note = "正在把大视频压成小样，等几秒…"
        self.update()
        if self._video_thread is not None and self._video_thread.isRunning():
            return
        self._video_thread = VideoThread(path, self)
        self._video_thread.ready.connect(self._on_video_ready)
        self._video_thread.failed.connect(self._on_video_failed)
        self._video_thread.start()

    def _on_video_ready(self, path):
        if not path:
            self._on_video_failed("压出来的小样是空的")
            return
        if self._theme != "自定义 MP4":
            return  # 压的过程中已经换主题了，这份小样不用了
        print(f"[THEME] 用小样播放 {path}")
        self._video_note = ""
        self._play_video(path)

    def _on_video_failed(self, why):
        print(f"[THEME] 视频用不了：{why}")
        self._video_note = "这个视频太大或压不出来，换个小一点的"
        self.update()

    def _play_video(self, path):
        """真起播放器：静音、循环、只留画面。"""
        print(f"[THEME] 播放背景视频 {Path(path).name}")
        player = QMediaPlayer(self)
        audio = QAudioOutput(self)
        audio.setMuted(True)  # 背景视频不发声，声音只留给唤醒和回答
        player.setAudioOutput(audio)
        sink = QVideoSink(self)
        player.setVideoSink(sink)
        sink.videoFrameChanged.connect(self._on_frame)
        player.setLoops(QMediaPlayer.Loops.Infinite)
        player.setSource(QUrl.fromLocalFile(str(path)))
        player.play()
        self._player = player

    def _on_frame(self, frame):
        """背景只当画，不追求帧率：4K/240fps 每帧都转图片会把 CPU 顶满。"""
        if frame is None or not frame.isValid():
            return
        now = time.perf_counter()
        if (now - self._frame_at) * 1000 < VIDEO_FRAME_GAP_MS:
            return
        self._frame_at = now
        image = frame.toImage()
        if image.width() > VIDEO_WIDTH:
            image = image.scaledToWidth(
                VIDEO_WIDTH, Qt.TransformationMode.SmoothTransformation
            )
        self._frame = image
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
    """自绘的关闭叉：不依赖字体里的 ✕ 字形，悬停/按下自己描。

    点下去只发 clicked 信号，不直接关窗口——收起还是停止思考，由窗口决定。
    """

    clicked = pyqtSignal()

    def __init__(self, parent=None, size=28, tip="停止"):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(tip)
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
            print("[UI] 叉被按下")
            self.clicked.emit()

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


def _plain_markup(text):
    """看板里的字先用这个洗一遍：Markdown 记号去掉，留干净的正文。

    只洗记号不动内容：代码块留着（只是把 ``` 那几行去掉），
    列表的 - 换成 ·，标题的 # 去掉，链接只留文字。
    """
    body = str(text or "")
    body = re.sub(r"^\s{0,3}#{1,6}\s*", "", body, flags=re.M)
    body = re.sub(r"^\s{0,3}[-*+]\s+", "· ", body, flags=re.M)
    body = re.sub(r"```[A-Za-z0-9_+.-]*\n?", "", body)
    body = re.sub(r"`([^`]*)`", r"\1", body)
    body = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", body)
    body = re.sub(r"\[([^\]]*)\]\(([^)]*)\)", r"\1", body)
    body = body.replace("**", "").replace("__", "").replace("~~", "")
    body = re.sub(r"\n{3,}", "\n\n", body)
    return body.strip()


class WrapLabel(QLabel):
    """会按给定宽度回算自己该多高的标签。

    QLabel 自带的 heightForWidth 在这套无边框透明窗口里靠不住（量出来的行数
    常常偏少一行），干脆自己用 fontMetrics 量一遍。答案框要不要长滚动条，全靠这个数。
    """

    def __init__(self, text="", parent=None):
        super().__init__(text, parent)
        self.setWordWrap(True)
        self.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

    def height_for(self, width):
        """这段字在 width 宽度下排出来有多高。"""
        if width <= 0:
            return 0
        rect = self.fontMetrics().boundingRect(
            QRect(0, 0, int(width), 100000), int(Qt.TextFlag.TextWordWrap), self.text()
        )
        return max(rect.height(), self.fontMetrics().lineSpacing())


class AnswerBox(QScrollArea):
    """小窗里那块回答：字多了自己长高，长到顶就出滚动条。

    以前是一个裸 QLabel，高度锁死 96 像素：字一多后半段直接被裁掉，
    既看不到也滚不动（用户就是被这个坑到的）。现在套一层滚动区，
    底色和圆角照旧，右边给一条细滚动条，字号还能从外观页调。
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setWidgetResizable(False)  # 宽度高度都自己算，交给 Qt 反而算不准
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setStyleSheet(
            "QScrollArea{background:rgba(255,255,255,10);border:none;border-radius:10px;}"
            "QScrollArea>QWidget>QWidget{background:transparent;}"
            "QScrollBar:vertical{width:8px;background:transparent;margin:6px 2px;}"
            "QScrollBar::handle:vertical{background:rgba(124,247,208,90);border-radius:4px;}"
            "QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{height:0;}"
        )
        self._label = WrapLabel("", self)
        # 内边距走 contentsMargins：字不贴着框边，滚动条也不压字
        self._label.setContentsMargins(ANSWER_PAD, ANSWER_PAD_Y, ANSWER_PAD, ANSWER_PAD_Y)
        self.setWidget(self._label)
        self._pt = ANSWER_PT
        self._fitting = False
        self.apply_font(ANSWER_PT)

    def apply_font(self, pt):
        """换字号：宽度不变、字变大，行数跟着变，量一遍高度重新排。"""
        self._pt = int(pt)
        self._label.setStyleSheet(
            f"color:#DCE7F2;font-size:{self._pt}pt;background:transparent;"
        )
        self._fit()

    def setText(self, text):
        self._label.setText(text)
        self._fit()
        self.verticalScrollBar().setValue(0)  # 新答案从头看，别停在上一条的位置

    def text(self):
        return self._label.text()

    def _fit(self):
        """量一次内容高度：短的贴着内容，长到 ANSWER_MAX_H 就停下，多出来靠滚。"""
        if self._fitting:
            return
        self._fitting = True
        try:
            width = max(120, self.viewport().width() - ANSWER_PAD * 2)
            self._label.setFixedWidth(width)
            need = self._label.height_for(width) + ANSWER_PAD_Y * 2
            box = min(max(need, ANSWER_MIN_H), ANSWER_MAX_H)
            self.setFixedHeight(box)
            self._label.setFixedHeight(max(need, box))
        finally:
            self._fitting = False

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit()


class AnswerBoard(QWidget):
    """长回答的看板：大标题 + 可滚动的正文 + 右下角三个操作 + 右上角叉。

    自己不画背景——底下的主窗口已经把渐变底色画好了，
    这里只摆内容，窗口一放大，字就铺在整块玻璃上。
    """

    done = pyqtSignal()  # 完成：收起并结束
    replay = pyqtSignal()  # 播放语音：重念一遍
    cancel = pyqtSignal()  # 取消：停嘴、收起

    def __init__(self, parent, text, title="Aurora Echo", body_pt=None):
        super().__init__(parent)
        print("[BOARD] 搭看板")
        self.setAutoFillBackground(False)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        top = QHBoxLayout()
        top.setContentsMargins(40, 24, 40, 0)
        top.addStretch(1)
        self._close = CloseButton(self)
        self._close.clicked.connect(self.cancel.emit)
        top.addWidget(self._close)
        root.addLayout(top)
        root.addSpacing(12)

        # 正文栏要"最大"：默认吃满整屏，只按 BOARD_SIDE_MS 在两边留一条缝，
        # 上离标题、下离按钮都按 BOARD_GAP_MS 让开。想收窄就把 BOARD_TEXT_MAX_W 填成像素值。
        inner = QWidget(self)
        if BOARD_TEXT_MAX_W > 0:
            inner.setMaximumWidth(BOARD_TEXT_MAX_W)
            print(f"[BOARD] 正文栏封顶 {BOARD_TEXT_MAX_W}")
        col = QVBoxLayout(inner)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)

        head = QLabel(title, inner)
        head_font = QFont("Segoe UI", BOARD_TITLE_PT, QFont.Weight.Light)
        head_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, BOARD_TITLE_SPACING)
        head.setFont(head_font)
        head.setAlignment(Qt.AlignmentFlag.AlignCenter)
        head.setStyleSheet(f"color:{COLOR_TEXT};")
        col.addWidget(head)
        col.addSpacing(BOARD_GAP_MS)

        # 正文用 QLabel 套滚动区，不用 QTextEdit：
        # QTextEdit 在这套无边框透明窗口里量汉字宽度会失准，字挤成一坨；
        # QLabel 走的是同一套绘制路径，标题能画正，它也能。
        area = QScrollArea(inner)
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setStyleSheet(
            "QScrollArea{background:rgba(255,255,255,16);"
            "border:1px solid rgba(255,255,255,32);border-radius:12px;}"
            "QScrollArea>QWidget>QWidget{background:transparent;}"
            "QScrollBar:vertical{width:8px;background:transparent;margin:6px 2px;}"
            "QScrollBar::handle:vertical{background:rgba(124,247,208,90);border-radius:4px;}"
            "QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{height:0;}"
        )
        self._body = QLabel(text, area)
        self._body.setWordWrap(True)
        self._body.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self._body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        body_font = QFont("Microsoft YaHei UI", int(body_pt or BOARD_BODY_PT))
        self._body.setFont(body_font)
        # 这里只走纯文本：这套无边框透明窗口里，富文本排版量汉字宽度会失准，
        # 字会挤成一坨。Markdown 记号先用 _plain_markup() 洗掉，读起来一样清楚。
        self._body.setText(_plain_markup(text))
        self._body.setStyleSheet(
            "color:#DCE7F2;background:transparent;padding:16px 20px;"
        )
        area.setWidget(self._body)
        print(f"[BOARD] 正文落地，{len(text)} 字")
        col.addWidget(area, 1)
        col.addSpacing(BOARD_GAP_MS)

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(12)
        row.addStretch(1)
        for label, signal, accent in (
            ("取消", self.cancel, False),
            ("播放语音", self.replay, False),
            ("完成", self.done, True),
        ):
            btn = QPushButton(label, inner)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setFixedHeight(BOARD_BTN_H)
            btn.setMinimumWidth(BOARD_BTN_W)
            if accent:
                btn.setStyleSheet(
                    "QPushButton{color:#08210F;background:rgba(124,247,208,215);"
                    "border:none;border-radius:10px;font-size:10pt;}"
                    "QPushButton:hover{background:rgba(124,247,208,245);}"
                )
            else:
                btn.setStyleSheet(
                    "QPushButton{color:#DCE7F2;background:rgba(255,255,255,16);"
                    "border:1px solid rgba(255,255,255,40);border-radius:10px;"
                    "font-size:10pt;}"
                    "QPushButton:hover{background:rgba(255,255,255,34);}"
                )
            btn.clicked.connect(signal.emit)
            row.addWidget(btn)
        col.addLayout(row)

        wrap = QHBoxLayout()
        wrap.setContentsMargins(BOARD_SIDE_MS, 0, BOARD_SIDE_MS, BOARD_BOTTOM_MS)
        wrap.addWidget(inner, 1)
        root.addLayout(wrap, 1)

    def set_body_pt(self, pt):
        """看板开着的时候改字号：正文立刻跟着变，滚动位置不动。"""
        pt = int(pt)
        self._body.setFont(QFont("Microsoft YaHei UI", pt))
        print(f"[BOARD] 正文 {pt}pt")

    def keyPressEvent(self, event):
        """看板里按 Esc 等于取消：全屏状态下没有别的出口。"""
        if event.key() == Qt.Key.Key_Escape:
            print("[BOARD] Esc 取消")
            self.cancel.emit()
            return
        super().keyPressEvent(event)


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
    """把回答拆成句子一句一句合成：第一句好了就先播，后面边播边合成。

    整段一起合成的话，279 字要等好几秒才有声音；拆开之后第一句通常一秒内就能开口。
    合成顺序和播放顺序一致，靠 ready 信号按顺序丢给界面排队。
    """

    ready = pyqtSignal(str)  # 一句合成好了（mp3 / wav 路径）
    failed = pyqtSignal(str)  # 一句都没成就整条放弃，交给上层降级
    done = pyqtSignal()  # 全部句子都合完了

    def __init__(self, parent, tts, parts, voice, kind="edge"):
        super().__init__(parent)
        self._tts = tts
        self._parts = list(parts)
        self._voice = voice
        self._kind = kind
        self._alive = True
        self._sent = 0

    def stop(self):
        """被打断了：下一句合成前就退出，已经出来的文件由界面负责删。"""
        print("[TTS] 流水线收到停止指令")
        self._alive = False

    def run(self):
        print(f"[TTS] 流水线开跑（{self._kind}），{len(self._parts)} 句")
        for index, part in enumerate(self._parts, 1):
            if not self._alive:
                print(f"[TTS] 第 {index} 句前被打断，收工")
                return
            try:
                if self._kind == "local":
                    path = self._tts.synth_local(part, self._voice)
                else:
                    path = self._tts.synth_edge(part, self._voice)
            except Exception as exc:
                print(f"[TTS] 第 {index} 句没合成出来：{exc}")
                if not self._sent:
                    self.failed.emit(str(exc))  # 第一句就废，整条换嗓子
                    return
                continue  # 后面某句废了，跳过接着念
            if not self._alive:
                print(f"[TTS] 第 {index} 句合成完但已被打断，丢掉")
                try:
                    os.remove(path)
                except OSError:
                    pass
                return
            self._sent += 1
            print(f"[TTS] 第 {index} 句就绪，交给播放队列")
            self.ready.emit(path)
        print("[TTS] 流水线全部合成完")
        self.done.emit()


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
        self._report_models()  # 先把三个模型的大小写进日志，丢了好查
        self._unpack_voice()  # 先解语音模型：解压那 7 秒正好塞进加载阶段
        tray_ok = self._start_tray()
        model_ok = self._warm_model()
        print(f"[LOAD] loader finished: model {'ok' if model_ok else 'not ready'}, "
              f"tray {'ok' if tray_ok else 'failed'}, took {time.perf_counter() - began:.2f} s")
        self.done.emit(model_ok, tray_ok)

    def _report_models(self):
        """三个模型各有多大，写一行日志。

        Pro 的模型是常驻的，万一被谁删了，从这行就能一眼看出来少了哪块。
        """
        models = APP_DIR / "assets" / "models"
        for name, need in (
            ("sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17", 220),
            ("vits-piper-zh_CN-xiao_ya-medium-int8", 15),
        ):
            path = models / name
            try:
                size = sum(f.stat().st_size for f in path.rglob("*") if f.is_file())
            except OSError:
                size = 0
            mb = size / 1048576
            if size == 0:
                print(f"[MODEL] missing: {name}")
            elif mb < need:
                print(f"[MODEL] incomplete: {name} only {mb:.1f} MB")
            else:
                print(f"[MODEL] {name} {mb:.1f} MB")

    def _unpack_voice(self):
        """Pro 版模型常驻：在盘上就直接过，不解压。

        标准版那边才是"分卷现解"，Pro 这里留一次校验兜底（模型被删了还能救回来）。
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
        self._pinned = False  # 快捷键叫出来的窗口钉住，答完不收；唤醒词叫出来的才自动收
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
        self._speech_busy = False  # 正在念：这期间不许收窗口，不然话还没念完人就没了
        self._play_queue = []  # 已合成好、排队等着播的句子路径
        self._speech_synth_done = True  # 流水线全合完了没
        self._hide_wanted = None  # 想收窗口，但被朗读挡住了，等念完补上
        self._voice_player = QMediaPlayer(self)
        self._voice_out = QAudioOutput(self)
        self._voice_out.setVolume(0.9)
        self._voice_player.setAudioOutput(self._voice_out)
        self._voice_player.mediaStatusChanged.connect(self._on_speech_status)
        self._voice_player.errorOccurred.connect(self._on_speech_error)

        # 盯系统嗓子那个进程：Popen 没有 Qt 的 finished 信号，只能轮询 poll()
        self._speech_timer = QTimer(self)
        self._speech_timer.setInterval(SPEECH_POLL_MS)
        self._speech_timer.timeout.connect(self._poll_speech_proc)

        # 答完自动收窗口的计时器：每次提问/打字/鼠标进来都要掐掉重排
        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self._auto_hide)

        # 长回答看板：展开时窗口变大、圆角推平，收起再还原
        self._board = None
        self._board_text = ""
        self._board_anim = None
        self._board_rect = None  # 看板到位后的绝对矩形，挪动时按它拉回来
        self._board_anim_running = False  # 放大动画在跑的时候别插手中途的位置
        self._board_snap_lock = False  # 自己 setGeometry 会触发 moveEvent，加锁防递归
        self._board_hidden = []  # 看板展开时被藏起来的控件和它们原来的可见状态
        self._corner = float(CORNER)  # 当前圆角，平时就是 CORNER，展开时推到 0
        self._compact_widgets = []  # 看板展开时要让位的那些小控件
        self._cancelled = False  # 刚被"停止"过：迟到的回答别再贴出来

        self._build()
        self._apply_backdrop(force=True)  # 背景模式先摆好，第一帧就是对的
        self._center_on_screen()
        self._fade_to_rest()
        self._start_voice()
        self._start_hotkeys()
        self._watch_config()
        self._start_loading()
        QTimer.singleShot(SPEECH_WARM_MS, self._warm_speech)  # 启动完悄悄把本地嗓子点着

    # ---------------- 界面 ----------------
    def _build(self):
        print("[UI] 摆放主窗口控件")
        root = QVBoxLayout(self)
        root.setContentsMargins(40, 22, 40, 36)
        root.setSpacing(0)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.addStretch(1)
        # 这个叉不再关程序：只把正在想的、正在听的那件事停下来
        self._close_btn = CloseButton(self, tip="停止思考 / 停止录音")
        self._close_btn.clicked.connect(self._cancel_current)
        top.addWidget(self._close_btn)
        root.addLayout(top)

        root.addStretch(2)

        title = QLabel("AuroraEcho", self)
        title_font = QFont("Segoe UI", 20, QFont.Weight.Light)
        title_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 6)
        title.setFont(title_font)
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet("color:" + COLOR_TEXT + ";")
        root.addWidget(title)
        self._title = title  # 看板展开时要把这行小标题一起收起来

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

        # 回答那块：平时高度 0，答完才撑开，不占位置。
        # 里面是个滚动区——字多了能滚，字号能在外观页里调（见 _apply_fonts）。
        self._answer = AnswerBox(self)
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

        # 看板一展开，这一堆小控件全让位，只留一张大纸
        self._compact_widgets = [
            self._title,
            self._orb,
            self._label,
            self._ring,
            self._answer,
            self._input,
        ]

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
            tick_ms=OPACITY_TICK_MS,  # 改一次窗口透明度整窗要重合成，10ms 一跳够顺也不把 DWM 拖死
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
        self._apply_fonts()  # 开机先按配置排一遍字号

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
        self._apply_backdrop()  # 背景模式/颜色/图片/暗度变了就重烘
        self._apply_fonts()
        self._start_hotkeys()

    # ---------------- 快捷键 ----------------
    def _start_hotkeys(self):
        """把配置里的两个组合（唤出键、高级页那个）都注册上。

        配置改过了就整体重建一次——注册表是系统级的，改完不重注册等于没改。
        """
        print("[KEY] 注册快捷键")
        if os.environ.get("AURORA_MUTE") == "1":
            print("[KEY] AURORA_MUTE=1, hotkey skipped")
            return
        specs = {self._cfg.get("wake key") or "", self._cfg.get("hotkey") or ""}
        specs.discard("")
        if specs == set(self._hotkeys):
            return
        self._stop_hotkeys()
        for spec in sorted(specs):
            listener = HotkeyListener(self, spec)
            listener.fired.connect(lambda s=spec: self._on_hotkey(s))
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

    def _on_hotkey(self, spec=""):
        """按下快捷键：当作"叫了一声"——响一下、把窗口叫出来、下一句直接当问题。"""
        print(f"[KEY] 快捷键 {spec or '?'} 按下，把窗口叫出来")
        self._pinned = True  # 手动按出来的，就是要看要打字，答完别自己收
        print("[UI] 窗口钉住：这一轮不自动收起")
        self._cancel_auto_hide()
        self._set_status("我在听…", COLOR_READY)
        self._ring.spin()
        self._answer.hide()
        if self._cfg.get("wake sound") and self._cfg.get("wake chime"):
            play_sound("wake.mp3")
        if self._ear is not None:
            self._ear.expect_command()
        if not self._voice_only():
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
        if os.environ.get("AURORA_MUTE") == "1":
            # 自测用：插上耳机不碰麦，也别让环境人声把窗口叫出来
            print("[VOICE] AURORA_MUTE=1, mic skipped")
            return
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

    def _voice_only(self):
        """问答时不显示窗口：响一声、直接答、直接念，界面一点都不弹。"""
        return bool(self._cfg.get("voice only", False))

    def _on_woke(self):
        """听见「你好极光」：响一声，把窗口叫出来，然后等那一句。"""
        print("[WAKE] 听到唤醒词")
        self._pinned = False  # 喊一声叫出来的，答完该收就收
        if self._cfg.get("wake sound") and self._cfg.get("wake chime"):
            play_sound("wake.mp3")
        self._cancel_auto_hide()
        self._set_status("我在听…", COLOR_READY)
        self._ring.spin()  # 一圈光转起来，比四个字更能说明"我在听"
        self._answer.hide()
        if self._cfg.get("wake popup") and not self._voice_only():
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
        self._board_force_close()  # 看板还开着就先拆掉，别让新问题藏在下面
        self._cancelled = False  # 新的一句开始，把上一句的"停止"状态清掉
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

    def _font_pt(self, key, fallback):
        """读用户设的字号：不是数、超出范围的都退回默认，别让界面炸掉。"""
        try:
            return max(ANSWER_PT_MIN, min(ANSWER_PT_MAX, int(self._cfg.get(key, fallback))))
        except (TypeError, ValueError):
            return fallback

    def _apply_fonts(self):
        """按配置把小窗和看板的字号重设一遍。

        设置窗是另一个进程，它写盘之后这边 _poll_config 两秒内会跟上来，
        所以外观页里拖完不用重启，窗口下一句回答就是新字号。
        """
        answer_pt = self._font_pt("answer pt", ANSWER_PT)
        board_pt = self._font_pt("board pt", BOARD_BODY_PT)
        self._answer.apply_font(answer_pt)
        if self._board is not None:
            self._board.set_body_pt(board_pt)
        print(f"[UI] 字号：{answer_pt}pt / {board_pt}pt")

    def _show_answer(self, text):
        """答完：把回答铺在下边，圆环补成整圈，然后按字数留一会儿再收窗口。

        结束不响音效——话已经说完了，别再吵一下。
        """
        print(f"[UI] 显示回答 {len(text)} 字")
        body = (text or "").strip() or "（没有回答）"
        if self._quitting:
            return  # 已经在退了，迟到的回答别再往界面上贴
        if self._cancelled:
            self._cancelled = False
            print("[UI] 这句刚被停止过，迟到的回答丢掉")
            return
        self._answer.setText(body)
        self._answer.show()
        self._ring.complete()
        print(f"[AI] 回答落地，{len(body)} 字")
        self._set_status(self._cfg["loaded label"], COLOR_READY)
        self._speak(body)  # 先开口：_arm_auto_hide 看到在念就会往后压
        if len(body) >= LONG_ANSWER_CHARS and not self._voice_only() and self.isVisible():
            print(f"[BOARD] 超过 {LONG_ANSWER_CHARS} 字，摊成全屏看板")
            self._expand_board(body)  # 看板开着的时候不排自动收起
            return
        self._arm_auto_hide(body)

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
        """打断上一句：掐合成流水线、清播放队列、掐进程、删临时音频。"""
        print("[TTS] 停止朗读")
        self._speech_busy = False
        self._speech_timer.stop()  # 旧进程要掐了，别再盯它
        self._speech_synth_done = True  # 旧的流水线作废，别让回调以为还在合
        if self._speech is not None:
            try:
                self._speech.stop()
            except Exception:
                pass
            self._speech = None
        if self._play_queue:
            print(f"[TTS] 扔掉排队的 {len(self._play_queue)} 句")
            for path in self._play_queue:
                try:
                    os.remove(path)
                except OSError:
                    pass
            self._play_queue.clear()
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

    def _warm_speech(self):
        """开机静默预热本地嗓子：省掉第一句那 1.4 秒的模型加载。"""
        mod = self._tts_module()
        if mod is None:
            return
        if mod.engine(self._cfg) != mod.LOCAL_ENGINE:
            print("[TTS] 当前不用本地嗓子，跳过预热")
            return
        print("[TTS] 预热本地嗓子")
        threading.Thread(target=self._warm_local_worker, args=(mod,), daemon=True).start()

    def _warm_local_worker(self, mod):
        """预热放后台线程：模型加载别堵界面。"""
        mod.warm_local()

    def _speech_done(self):
        """一句念完了：这时候才允许收窗口。"""
        self._speech_busy = False
        print("[TTS] 本句念完")
        if self._hide_wanted:
            text, self._hide_wanted = self._hide_wanted, None
            self._arm_auto_hide(text, tail=True)  # 念都念完了，留一小会儿就够

    def _watch_speech(self):
        """系统嗓子是 Popen，没信号可接，开个定时器盯它什么时候念完。"""
        print("[TTS] 盯系统嗓子进程")
        self._speech_timer.start()

    def _poll_speech_proc(self):
        """每 SPEECH_POLL_MS 问一次：进程还在不在？不在就说明这句念完了。"""
        proc = self._speech_proc
        if proc is None:
            print("[TTS] 进程句柄没了，收摊")
            self._speech_timer.stop()
            self._speech_done()
            return
        if proc.poll() is None:
            return
        print(f"[TTS] 系统嗓子退出，code {proc.returncode}")
        self._speech_proc = None
        self._speech_timer.stop()
        self._speech_done()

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
        self._speech_busy = True
        if name == "Edge TTS" or name == mod.LOCAL_ENGINE:
            kind = "edge" if name == "Edge TTS" else "local"
            print(f"[TTS] 走合成流水线，kind={kind}")
            self._speak_thread(mod, body, kind, self._speech_fallback)
            return
        voice = str(self._cfg.get("tts voice") or "")
        self._speech_proc = mod.speak_system(body, voice)
        if self._speech_proc is None:
            self._speech_done()  # 起不来就当念完了，别把窗口一直摁着
            return
        self._watch_speech()

    def _speak_thread(self, mod, body, kind, on_fail):
        """起一条合成流水线：逐句合成，好的先排队播，不等整段。"""
        parts = mod.split(body)
        if not parts:
            self._speech_done()
            return
        print(f"[TTS] 起合成流水线 {kind}，{len(parts)} 句，失败交给 {on_fail.__name__}")
        self._speech_synth_done = False
        # 两条嗓子各有各的音色表：本地读「断网音色」，Edge 读在线音色 id
        if kind == "local":
            voice = mod.local_voice(self._cfg)
        else:
            voice = mod.edge_voice(self._cfg)
        self._speech = SpeechThread(self, mod, parts, voice, kind)
        self._speech.ready.connect(self._enqueue_speech)
        self._speech.failed.connect(on_fail)
        self._speech.done.connect(self._speech_all_ready)
        self._speech.start()

    def _enqueue_speech(self, path):
        """一句合成好了就进播放队列；播放器空着就立刻开口。"""
        if not path:
            return
        self._play_queue.append(path)
        print(f"[TTS] 入队 {len(self._play_queue)} 句待播")
        if self._voice_player.mediaStatus() in (
            QMediaPlayer.MediaStatus.NoMedia,
            QMediaPlayer.MediaStatus.EndOfMedia,
            QMediaPlayer.MediaStatus.InvalidMedia,
        ):
            self._play_next()

    def _speech_all_ready(self):
        """最后一句也合成完了：播完队里剩下的就能收尾。"""
        self._speech_synth_done = True
        print(f"[TTS] 全部合成完，队列里还剩 {len(self._play_queue)} 句")
        if not self._play_queue and not self._speech_file:
            self._speech_done()

    def _play_next(self):
        """播下一句；队空了但还在合成，就安静等着，别把 busy 放了。"""
        if not self._play_queue:
            print("[TTS] 队列空了")
            if self._speech_synth_done and not self._speech_file:
                self._speech_done()
            return
        path = self._play_queue.pop(0)
        self._speech_file = path
        print(f"[TTS] 播放 {path}，还剩 {len(self._play_queue)} 句")
        self._voice_player.setSource(QUrl.fromLocalFile(path))
        self._voice_player.play()

    def _speech_fallback(self, why):
        """线上嗓子不响（断网、没装包）：先试本地离线，再退回系统自带。"""
        print("[朗读] Edge 没播成：", why)
        mod = self._tts_module()
        if mod is None or not self._speech_text:
            self._speech_busy = False
            return
        if mod.local_ready():
            print("[朗读] 改用本地离线嗓音")
            self._speak_thread(mod, self._speech_text, "local", self._speech_fallback_system)
            return
        self._speech_fallback_system("本地模型也没装")

    def _speech_fallback_system(self, why=""):
        """最后一道：Windows 系统嗓子，机械但一定在。"""
        print("[朗读] 落到系统嗓子：", why or "上一档没成")
        mod = self._tts_module()
        if mod is None or not self._speech_text:
            self._speech_busy = False
            return
        try:
            self._speech_proc = mod.speak_system(
                self._speech_text, str(self._cfg.get("tts voice") or "")
            )
        except Exception as exc:
            print("[朗读] 系统嗓子也起不来：", exc)
            self._speech_proc = None
        if self._speech_proc is None:
            self._speech_done()
            return
        self._watch_speech()

    def _on_speech_error(self, *_args):
        """播放器出错（文件坏了、设备被占）：跳过这句，接着播下一句。"""
        print("[朗读] 播放器报错，跳过这一句")
        self._release_speech_file()
        self._play_next()

    def _on_speech_status(self, status):
        if status != QMediaPlayer.MediaStatus.EndOfMedia:
            return
        print("[朗读] 这句念完，看还有没有下一句")
        self._voice_player.stop()
        self._release_speech_file()
        self._play_next()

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
        self._hide_wanted = None  # 连"等念完再收"的意向一起撤掉
        if self._hide_timer.isActive():
            self._hide_timer.stop()

    def _arm_auto_hide(self, text, tail=False):
        """按字数排一个"多久之后收起来"的表。

        短答案两秒多就够，长答案按每字 45ms 往上加，最多 12 秒。
        念完之后补排的那一次（tail）只留 ANSWER_TAIL_MS，不然等于又等一整轮。
        只有打字框里有字才不排——那是在写下一句。
        鼠标停在窗口上不拦：光标常常就停在窗口中间，一拦就永远收不起来了。
        """
        print("[UI] 自动收起计时开始")
        self._hide_timer.stop()  # 重排就静默掐掉上一段，别在日志里喊"取消"
        if self._pinned:
            print("[UI] 窗口是快捷键钉住的，不排自动收起")
            return
        if self._board is not None:
            print("[UI] 看板开着，不排自动收起")
            return  # 大看板开着的时候，收窗口的活儿交给三个按钮
        if self._speech_busy:
            # 还在念：先记下来，等这一句真的念完再排表，否则念到一半窗口就没了
            self._hide_wanted = text
            print("[UI] 还在朗读，等念完再收窗口")
            return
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
        span = int(ANSWER_TAIL_MS if tail else min(ANSWER_MAX_MS, ms))
        self._hide_timer.start(span)
        print(f"[UI] auto hide in {span} ms")

    def _auto_hide(self):
        """到点了：真要收的话先淡出去。正在打下一句就再等等。"""
        print("[UI] 自动收起窗口")
        if self._board is not None:
            print("[UI] 看板开着，先不收")
            return
        if self._speech_busy:
            # 还有半句没念完：记一笔，等念完再收，绝不把这句掐掉
            print("[UI] still speaking, hold the window")
            self._hide_wanted = self._answer.text()
            return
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

    # ---------------- 长回答看板 ----------------
    def _board_target_rect(self):
        """看板要占多大：默认铺满整个工作区（真全屏）。

        比例和上限都留在配置里：想把看板留小一圈，
        把 BOARD_W_RATIO / BOARD_H_RATIO 调小，或者给 MAX 填个像素值（0 = 不限）。
        """
        screen = QApplication.primaryScreen()
        area = screen.availableGeometry() if screen is not None else self.geometry()
        width = int(area.width() * BOARD_W_RATIO)
        height = int(area.height() * BOARD_H_RATIO)
        if BOARD_MAX_W > 0:
            width = min(width, BOARD_MAX_W)
        if BOARD_MAX_H > 0:
            height = min(height, BOARD_MAX_H)
        box = QRect(0, 0, max(width, WINDOW_WIDTH), max(height, WINDOW_HEIGHT))
        box.moveCenter(area.center())
        print(f"[BOARD] 目标尺寸 {box.width()}×{box.height()}（工作区 {area.width()}×{area.height()}）")
        return box

    def _expand_board(self, text):
        """长回答：先淡淡压到半透明，再同步放大、圆角一路推平。"""
        print(f"[BOARD] 展开看板，{len(text)} 字")
        self._cancel_auto_hide()
        self._board_text = text
        # 每次都从屏幕正中长出去：上一次可能被拖到别处，不能拿旧位置当起点
        self._center_on_screen()
        base = QRect(self.geometry())
        target = self._board_target_rect()
        self._animate_opacity(
            self.windowOpacity(),
            BOARD_OPACITY,
            BOARD_FADE_MS,
            lambda: self._board_grow(base, target),
        )

    def _board_grow(self, base, target):
        """第二步：窗口长大。宽、高、位置共用一条时间轴。"""
        print("[BOARD] 开始放大")
        prev = self._board_anim
        if prev is not None:
            prev.stop()
        self._board_anim_running = True
        self._board_anim = Motion(
            self,
            lambda v: self._board_frame(base, target, v, CORNER, 0.0),
            BOARD_EXPAND_MS,
            QEasingCurve.Type.InOutQuint,  # 两头更缓，动起来像被吸过去，不是弹出来
            self._board_open,
            tick_ms=BOARD_TICK_MS,
        ).start()

    def _board_frame(self, base, target, v, corner_a, corner_b):
        """一帧：宽、高、中心点都用同一个 v，两边绝对不会一个先到。

        圆角也跟着同一个进度从 corner_a 推到 corner_b，
        所以看着是"一边长大，角一边被推平"，不是先变大再改角。
        """
        w = int(round(base.width() + (target.width() - base.width()) * v))
        h = int(round(base.height() + (target.height() - base.height()) * v))
        cx = base.center().x() + (target.center().x() - base.center().x()) * v
        cy = base.center().y() + (target.center().y() - base.center().y()) * v
        box = QRect(0, 0, max(1, w), max(1, h))
        box.moveCenter(QPoint(int(round(cx)), int(round(cy))))
        self.setGeometry(box)  # 尺寸一变 Qt 自己就会重画，不用再 update 一次
        self._corner = corner_a + (corner_b - corner_a) * v

    def _board_open(self):
        """窗口已经放到最大：小控件让位，换上大纸。"""
        print("[BOARD] 摆上看板内容")
        if self._board is not None:
            return
        self._board_anim_running = False
        self._board_rect = self._board_target_rect()  # 之后谁敢挪窗口，就按这个矩形拉回来
        self.setGeometry(self._board_rect)  # 落地精确对齐，抹掉最后一帧的取整误差
        self._board_hidden = [(widget, widget.isVisible()) for widget in self._compact_widgets]
        for widget in self._compact_widgets:
            widget.hide()
        self._board = AnswerBoard(
            self, self._board_text, body_pt=self._font_pt("board pt", BOARD_BODY_PT)
        )
        self._board.setGeometry(self.rect())
        self._board.done.connect(self._board_finish)
        self._board.replay.connect(self._board_replay)
        self._board.cancel.connect(self._board_cancel)
        self._board.show()
        self._board.raise_()
        self._board.setFocus(Qt.FocusReason.OtherFocusReason)  # 让 Esc 能落到看板上
        print("[BOARD] 放大到位，透明度回到 1.0")
        self._animate_opacity(BOARD_OPACITY, 1.0, BOARD_SETTLE_MS)

    def _board_replay(self):
        """播放语音：把这段重新念一遍。"""
        print("[BOARD] 重念一遍")
        self._stop_speech()
        self._speak(self._board_text)

    def _board_finish(self):
        """完成：停嘴、收起、回托盘。"""
        print("[BOARD] 完成")
        self._stop_speech()
        self._collapse_board()

    def _board_cancel(self):
        """取消：立刻停嘴，内容也不留。"""
        print("[BOARD] 取消")
        self._stop_speech()
        self._answer.setText("")
        self._answer.hide()
        self._collapse_board()

    def _collapse_board(self):
        """缩回原来的小窗：圆角重新长出来，然后淡出隐藏。"""
        print("[BOARD] 收起看板")
        box = QRect(self.geometry())
        if self._board is not None:
            self._board.hide()
            self._board.deleteLater()
            self._board = None
        self._board_rect = None  # 看板没了，锁存的矩形也作废
        self._cancel_auto_hide()
        target = QRect(0, 0, WINDOW_WIDTH, WINDOW_HEIGHT)
        target.moveCenter(self._screen_center())  # 一律回正中，不跟着旧位置走
        prev = self._board_anim
        if prev is not None:
            prev.stop()
        self._board_anim_running = True  # 收起也算在动：背景别按每帧尺寸重烘
        self._board_anim = Motion(
            self,
            lambda v: self._board_frame(box, target, v, 0.0, CORNER),
            BOARD_COLLAPSE_MS,
            QEasingCurve.Type.InOutCubic,
            self._board_closed,
        ).start()

    def _board_closed(self):
        """缩完了：小控件归位，然后照常淡出隐藏。"""
        print("[BOARD] 收回小窗")
        self._board_anim_running = False
        self._restore_compact()
        self._fade_out_and_hide()

    def _restore_compact(self):
        """把刚才让位的小控件按原样摆回去。"""
        print("[BOARD] 小控件归位")
        for widget, was_visible in getattr(self, "_board_hidden", []):
            if was_visible:
                widget.show()
        self._board_hidden = []

    def _board_force_close(self):
        """不带动画地把看板拆掉：新问题来了、或者要退出的时候用。

        走正常收起那条路要 0.3 秒动画，还会顺手把窗口淡出隐藏，
        新问题正等着窗口，不能被这一套拖住。
        """
        if self._board is None:
            return
        print("[BOARD] 强制拆掉看板")
        self._board.hide()
        self._board.deleteLater()
        self._board = None
        self._corner = float(CORNER)
        target = QRect(0, 0, WINDOW_WIDTH, WINDOW_HEIGHT)
        target.moveCenter(self._screen_center())  # 一律回正中，不跟着旧位置走
        self._board_rect = None
        self._board_anim_running = False
        self._board_snap_lock = False
        self.setGeometry(target)
        self.setWindowOpacity(REST_OPACITY)
        self._restore_compact()
        self.update()

    def _cancel_current(self):
        """右上角那个叉：停止思考 / 停止录音 / 停止朗读，再把窗口收起来。

        以前这个叉直接 close()，麦克风和正在算的那句一起断，叫回来还要重新加载。
        现在只停当前这件事，程序留在托盘里。
        """
        print("[UI] 停止当前任务")
        self._cancelled = True
        self._stop_speech()
        self._cancel_auto_hide()
        self._ring.complete()
        self._answer.hide()
        self._set_status(self._cfg["loaded label"], COLOR_READY)
        thread = self._ask_thread
        if thread is not None and thread.isRunning():
            asker = self._asker
            cancel = getattr(asker, "cancel", None)
            if cancel is not None:
                try:
                    cancel()
                except Exception as exc:
                    print("[AI] 停止失败：", exc)
            else:
                print("[AI] 这个引擎没有 cancel，只能等它自己回来")
        if self._board is not None:
            self._board_cancel()
            return
        self._fade_out_and_hide()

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

    def hide(self):
        """真藏起来的时候把"钉住"一起放掉：下次再叫出来，收不收重新决定。"""
        if self._pinned:
            print("[UI] 窗口已收起，解除钉住")
            self._pinned = False
        super().hide()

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
        self._board_force_close()  # 上次要是没收干净，先把大窗拆掉再摆小窗
        self._corner = float(CORNER)  # 上次要是看板没收干净，圆角在这儿复位
        self._center_on_screen()  # 每次出现都摆回屏幕正中，不沿用上次被拖到的位置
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
        self._board_force_close()  # 大看板开着也得先拆，不然退出动画对着一块大白板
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
    # ---------------- Ultra：窗口背景 ----------------
    def _backdrop_mode(self):
        """配置里的背景模式；写歪了就退回渐变。"""
        mode = str(self._cfg.get("backdrop") or BACKDROP)
        return mode if mode in BACKDROP_MODES else BACKDROP_MODES[0]

    def _backdrop_dim(self):
        """0~90 的暗度：图片、透明、毛玻璃三种共用，保证字压在画上也看得清。"""
        try:
            value = int(self._cfg.get("backdrop dim", BACKDROP_DIM))
        except (TypeError, ValueError):
            value = BACKDROP_DIM
        return max(0, min(90, value))

    def _backdrop_key(self):
        """背景缓存的身份：模式、颜色、图片（带修改时间）、暗度，变一个就重烘。"""
        mode = self._backdrop_mode()
        image = str(self._cfg.get("backdrop image") or "")
        stamp = 0
        if mode == "图片" and image:
            try:
                stamp = Path(image).stat().st_mtime_ns
            except OSError:
                stamp = -1
        return (
            mode,
            str(self._cfg.get("backdrop color") or BACKDROP_COLOR),
            image,
            stamp,
            self._backdrop_dim(),
        )

    def _apply_backdrop(self, force=False):
        """模式一变：毛玻璃开/关跟着切，背景图重烘一次，窗口立刻重画。

        每两秒的配置轮询都会喊一声，但这里只在真的变了才动，不然每两秒
        把整张背景重烘一遍，动画期间就是白烧钱。
        """
        key = self._backdrop_key()
        if not force and key == getattr(self, "_bg_key", None):
            return
        self._bg_key = key
        self._bg_pix = None
        self._bg_image = None
        self._bg_image_key = None
        print(f"[BG] 窗口背景 {key[0]}，暗度 {key[4]}%")
        self._set_acrylic(key[0] == "毛玻璃")
        self.update()

    def _set_acrylic(self, on):
        """Windows 亚克力：SetWindowCompositionAttribute + ACCENT_ENABLE_ACRYLICBLURBEHIND。

        关的时候直接清成 ACCENT_DISABLED——有的机器上换成 BLURBEHIND 反而
        留一层糊底，清干净才不会"关了还毛着"。
        """
        if sys.platform != "win32":
            print("[BG] 不是 Windows，毛玻璃跳过")
            return
        try:
            import ctypes
            from ctypes import wintypes

            class ACCENT_POLICY(ctypes.Structure):
                _fields_ = [
                    ("AccentState", ctypes.c_int),
                    ("AccentFlags", ctypes.c_int),
                    ("GradientColor", ctypes.c_uint),
                    ("AnimationId", ctypes.c_int),
                ]

            class WINDOWCOMPOSITIONATTRIBDATA(ctypes.Structure):
                _fields_ = [
                    ("Attribute", ctypes.c_int),
                    ("Data", ctypes.c_void_p),
                    ("SizeOfData", ctypes.c_size_t),
                ]

            policy = ACCENT_POLICY()
            policy.AccentState = 4 if on else 0  # 4 = 亚克力，0 = 关
            policy.AccentFlags = 2 if on else 0
            policy.GradientColor = 0x99000000  # AABBGGRR：DWM 那层磨砂的底色
            data = WINDOWCOMPOSITIONATTRIBDATA()
            data.Attribute = 19  # WCA_ACCENT_POLICY
            data.SizeOfData = ctypes.sizeof(policy)
            data.Data = ctypes.cast(ctypes.pointer(policy), ctypes.c_void_p)
            user32 = ctypes.windll.user32
            ok = user32.SetWindowCompositionAttribute(
                wintypes.HWND(int(self.winId())), ctypes.byref(data)
            )
            print(f"[BG] 毛玻璃 {'开' if on else '关'}：{bool(ok)}")
        except Exception as exc:
            print("[BG] 毛玻璃设置失败：", exc)

    def _backdrop_image(self, size):
        """背景图按"桌面壁纸"那种铺满：等比放大到盖住整屏，居中裁掉多出来的边。

        缓存按 (路径, 修改时间, 尺寸) 走：换图、重新存图、窗口变形了才重读。
        """
        path = str(self._cfg.get("backdrop image") or "")
        if not path:
            return None
        try:
            stamp = Path(path).stat().st_mtime_ns
        except OSError:
            return None
        key = (path, stamp, size.width(), size.height())
        if key == getattr(self, "_bg_image_key", None):
            return getattr(self, "_bg_image", None)
        image = QPixmap(path)
        if image.isNull():
            print("[BG] 背景图读不出来：", path)
            return None
        scaled = image.scaled(
            size,
            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
            Qt.TransformationMode.SmoothTransformation,
        )
        left = max(0, (scaled.width() - size.width()) // 2)
        top = max(0, (scaled.height() - size.height()) // 2)
        cropped = scaled.copy(left, top, size.width(), size.height())
        self._bg_image = cropped
        self._bg_image_key = key
        print(f"[BG] 背景图已缩放 {image.width()}x{image.height()} → {size.width()}x{size.height()}")
        return cropped

    def _paint_aurora(self, painter, body, strength):
        """左上那团极光：渐变模式是主装饰，纯色/图片只留一点点提气。"""
        if strength <= 0:
            return
        glow = QRadialGradient(body.topLeft() + QPointF(150, 40), 340)
        glow.setColorAt(0.0, QColor(124, 247, 208, int(46 * strength)))
        glow.setColorAt(0.45, QColor(91, 209, 255, int(18 * strength)))
        glow.setColorAt(1.0, QColor(91, 209, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(glow)
        painter.drawRect(body)

    def _bg_pixmap(self):
        """把背景烘成一张图，逐帧只贴图。

        为什么要烘：渐变每帧重算是 6ms 上下，放大动画每秒要 125 帧，
        光背景就能把帧率拖死，看着就是"卡"。烘一次到屏幕大小，
        之后换尺寸只是把这张图缩放贴上去。
        Ultra 在这里分五种：渐变（原来那套）、纯色、图片（铺满 + 压暗）、
        透明（只留一层可调暗底，文字直接浮在桌面上）、毛玻璃（暗底交给 DWM 磨砂）。
        圆角不烘：那张图是整块矩形，贴的时候用圆角路径裁一下就行。
        """
        screen = QApplication.primaryScreen()
        screen_size = screen.availableGeometry().size() if screen is not None else self.size()
        # 动画里窗口尺寸每帧都不同，按窗口尺寸烘等于每帧重烘一遍，比原来还慢；
        # 这时候就用整屏那张缩小贴图。动画停了才按当前尺寸烘一张准的（只烘一次，静态窗口看不出来）。
        size = screen_size if getattr(self, "_board_anim_running", False) else self.size()
        pix = getattr(self, "_bg_pix", None)
        if pix is not None and pix.size() == size:
            return pix

        mode = self._backdrop_mode()
        dim = self._backdrop_dim()
        pix = QPixmap(size)
        pix.fill(Qt.GlobalColor.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        body = QRectF(0, 0, size.width(), size.height())

        if mode in ("透明", "毛玻璃"):
            # 只画一层可调暗底：透明模式给 0 就是全透，毛玻璃靠 DWM 在窗口后面磨
            if dim:
                p.setBrush(QColor(0, 0, 0, int(dim / 100 * 255)))
                p.drawRect(body)
        elif mode == "纯色":
            color = QColor(str(self._cfg.get("backdrop color") or BACKDROP_COLOR))
            if not color.isValid():
                color = QColor(BACKDROP_COLOR)
            p.setBrush(color)
            p.drawRect(body)
            self._paint_aurora(p, body, BACKDROP_AURORA * 0.7)
        elif mode == "图片":
            image = self._backdrop_image(size)
            if image is None:
                p.setBrush(QColor(BACKDROP_COLOR))
                p.drawRect(body)
            else:
                p.drawPixmap(body, image, QRectF(image.rect()))
                if dim:
                    p.setBrush(QColor(0, 0, 0, int(dim / 100 * 255)))
                    p.drawRect(body)
                self._paint_aurora(p, body, BACKDROP_AURORA * 0.45)
        else:  # 渐变
            fill = QLinearGradient(body.topLeft(), body.bottomRight())
            fill.setColorAt(0.0, QColor("#0A0F1E"))
            fill.setColorAt(0.55, QColor("#0E1526"))
            fill.setColorAt(1.0, QColor("#121A2E"))
            p.setBrush(fill)
            p.drawRect(body)
            self._paint_aurora(p, body, BACKDROP_AURORA)
        p.end()
        self._bg_pix = pix
        return pix

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        body = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(body, self._corner, self._corner)

        # 背景：一张贴图缩放上来，圆角靠裁剪，不再每帧算渐变
        painter.setClipPath(path)
        painter.drawPixmap(self.rect(), self._bg_pixmap())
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
    def moveEvent(self, event):
        """看板开着时窗口只许待在屏幕正中：谁挪了位置就立刻拽回去。

        放大动画自己一帧一帧改 geometry，那时候不能拦，所以用 _board_anim_running 放过；
        setGeometry 也会再触发一次 moveEvent，用 _board_snap_lock 掐掉递归。
        """
        super().moveEvent(event)
        if self._board is None or self._board_rect is None:
            return
        if self._board_anim_running or self._board_snap_lock:
            return
        if self.geometry() != self._board_rect:
            print("[BOARD] 看板被挪动，拉回全屏")
            self._board_snap_lock = True
            try:
                self.setGeometry(self._board_rect)
            finally:
                self._board_snap_lock = False

    def mousePressEvent(self, event):
        print("[UI] 按下窗口")
        if self._board is not None:
            print("[UI] 看板开着，不接受拖动")
            event.ignore()  # 全屏看板一拖就破功，直接不当拖动
            return
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_origin = (
                event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            )
            event.accept()

    def mouseMoveEvent(self, event):
        if self._board is not None:
            event.ignore()
            return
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

    def _screen_center(self):
        """屏幕工作区的正中点；拿不到屏幕就退回窗口当下的中心。"""
        screen = QApplication.primaryScreen()
        if screen is None:
            return self.geometry().center()
        return screen.availableGeometry().center()

    def _center_on_screen(self):
        print("[UI] 窗口居中")
        self.move(self._screen_center() - self.rect().center())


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
    """Pro 版的模型是常驻的：退出只清临时残渣，不删那 228MB onnx。

    删了下次启动又得等 7 秒解压，Pro 要的是"只有模型加载的时间"。
    真正的删除留给标准版（那边 listen.py 的 KEEP_MODEL 是 False）。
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

    # 只许一个在跑：多开就会出现两套麦克风、两套快捷键、两个窗口一起抢着弹，
    # 分不清是哪一个被叫醒的。第二个直接退，把舞台留给已经在跑的那个。
    # 锁的陈旧判定用默认 30 秒：万一上一个被强杀，锁文件不会被永久占着。
    lock = QLockFile(str(Path(tempfile.gettempdir()) / "AuroraEcho-Ultra.lock"))
    if not lock.tryLock(150):
        print("[APP] another AuroraEcho is already running, skip this instance")
        return 0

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

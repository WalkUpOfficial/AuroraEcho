"""AuroraEcho —— 整个软件本体都在这一个文件里，这里是总控。

当前只做开场：建窗口 -> 标题 AuroraEcho -> 透明度淡到 0.5
-> 左边"正在加载" + 右边 Steam 式环形不确定进度条。

后面接引擎的接缝只有一个：finish_loading()。
"""

import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path
import System32
import os

from PyQt6.QtCore import (
    QEasingCurve,
    QElapsedTimer,
    QObject,
    QPointF,
    QRectF,
    Qt,
    QThread,
    QTimer,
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
from PyQt6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

# ---------------- 可调常量 ----------------
WINDOW_WIDTH = 800
WINDOW_HEIGHT = 500
CORNER = 20
LOADING_OPACITY = 0.5  # 加载阶段半透明，能透出桌面，一眼看出"还在准备"
REST_OPACITY = 1.0  # 加载完成 / 从托盘唤回后的正常不透明度
FADE_MS = 600  # 开场淡入：1.0 → 0.5，唤回时 0 → 1.0 也用这个时长
FADE_OUT_MS = 320  # 藏进托盘前淡出：→ 0
HIDE_DELAY_MS = 500  # 加载完成后停多久开始淡出，改成 0 就是立刻收

MODEL = "qwen3:8b"  # 和 API-Engines/Ollama-ai-engine.py 用同一个模型
WARM_PROMPT = "你好！请说中文！"

# 启动配置：跟着脚本走，不管从哪个目录启动都能找到
CONFIG_PATH = Path(__file__).resolve().with_name("config") / "startup" / "AuroraEcho.json"
SETTINGS_PATH = Path(__file__).resolve().with_name("AuroraEcho-Settings.py")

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
}


def load_config():
    """读 startup 配置。

    文件缺失、JSON 半截、类型不对，一律退回默认值——
    一个配置文件不该有能力把整个软件拖死。
    """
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

    for key, default in DEFAULT_CONFIG.items():
        if key not in raw:
            continue
        value = raw[key]
        if isinstance(default, bool):
            if isinstance(value, bool):
                cfg[key] = value
            else:
                print(f"[配置] {key} 需要 true/false，收到 {value!r}，忽略")
        else:
            cfg[key] = str(value)
    return cfg

COLOR_TEXT = "#E6EEFF"
COLOR_DIM = "#8FA0BC"
COLOR_READY = "#7CF7D0"
COLOR_WARN = "#F0B36B"
STATUS_PT = 13  # "正在加载"的字号


# ---------------- 动画驱动 ----------------
ANIM_HZ = 180  # 目标刷新率：Qt 自带动画定时器只有 ~60Hz，曲线会被切成台阶
ANIM_TICK_MS = 5  # 定时器间隔（毫秒）；真正的进度按经过的真实时间算，所以不受抖动影响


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
        self._done = True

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


class LoadingThread(QThread):
    """"正在加载"背后真正在干的活：起托盘 + 预热模型。

    两件事都放这儿，是因为 import System32 一个人就要 8 秒
    （vosk、pygame、pyaudio 全被它拖进来），而这段时间窗口已经显示、
    圆环正在转——正好拿来把托盘和模型都准备好。
    """

    done = pyqtSignal(bool, bool)  # (模型就绪, 托盘就绪)

    def __init__(self, window):
        super().__init__(window)
        self._window = window

    def run(self):
        tray_ok = self._start_tray()
        model_ok = self._warm_model()
        self.done.emit(model_ok, tray_ok)

    def _start_tray(self):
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
                },
                on_exit=window.tray_quit.emit,
                left_button="Auto",
            )
        except Exception as exc:
            print("[托盘] 启动失败：", exc)
            return False
        return True

    def _warm_model(self):
        if not self._window._cfg.get("warm up ai", True):
            print("[预热] 配置关闭，跳过")
            return True
        try:
            import ollama

            ollama.generate(
                model=MODEL,
                prompt=WARM_PROMPT,
                keep_alive="30m",  # 点完这 30 分钟内模型留在显存里
                options={"num_predict": 1},  # 只为触发加载，不必真生成一整段
            )
            return True
        except Exception as exc:
            print("[预热失败]", exc)
            return False


class AuroraEchoWindow(QWidget):
    # 托盘的回调在 pystray 的线程里跑，一律用信号递回主线程再动界面
    tray_show = pyqtSignal()
    tray_settings = pyqtSignal()
    tray_quit = pyqtSignal()

    def __init__(self, config=None):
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

        self.tray_show.connect(self._show_from_tray)
        self.tray_settings.connect(self._open_settings)
        self.tray_quit.connect(self._quit)

        self._build()
        self._center_on_screen()
        self._fade_to_rest()
        self._start_loading()

    # ---------------- 界面 ----------------
    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(40, 22, 40, 44)
        root.setSpacing(0)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.addStretch(1)
        top.addWidget(CloseButton(self))
        root.addLayout(top)

        root.addStretch(5)

        title = QLabel("AuroraEcho", self)
        title_font = QFont("Segoe UI", 24, QFont.Weight.Light)
        title_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 6)
        title.setFont(title_font)
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet("color:" + COLOR_TEXT + ";")
        root.addWidget(title)

        root.addSpacing(48)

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

        root.addStretch(6)

    # ---------------- 开场动效 ----------------
    def _animate_opacity(self, start, end, duration, on_finished=None):
        """统一的透明度过渡：开场、藏进托盘、从托盘唤起都走它。

        用自研的高帧率驱动，不走 Qt 那套 ~60Hz 的动画定时器，
        淡入淡出才是一条平滑的坡，而不是看得见的几个台阶。
        """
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
        if not self._cfg["start animation"]:
            self.setWindowOpacity(LOADING_OPACITY)  # 关掉动效就直接以半透明出现，不淡入
            return

        self.setWindowOpacity(1.0)
        self._animate_opacity(1.0, LOADING_OPACITY, FADE_MS)

    def _start_loading(self):
        """加载阶段：淡入、圆环已经转起来了，剩下的活全丢进线程。

        托盘和模型都在这个线程里准备，跑完一起回调 finish_loading()。
        """
        self.tray_icon_path = self._write_tray_icon()
        self._loader = LoadingThread(self)
        self._loader.done.connect(self.finish_loading)
        self._loader.start()

    # ---------------- 对外接缝 ----------------
    def finish_loading(self, ok=True, tray_ok=True):
        """加载结束：圆环补成整圈停住，成功转绿、失败转琥珀色。"""
        if self._loading_done:
            return
        self._loading_done = True
        self._tray_ready = tray_ok
        self._ring.complete()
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
        if not SETTINGS_PATH.exists():
            print("[设置] 还没建 AuroraEcho-Settings.py，跳过")
            return

        # 用 pythonw 启动，否则会跟着弹一个黑色控制台
        exe = Path(sys.executable).with_name("pythonw.exe")
        subprocess.Popen([str(exe if exe.exists() else sys.executable), str(SETTINGS_PATH)])
        print("[设置] 已打开", SETTINGS_PATH.name)

    # ---------------- 系统托盘 ----------------
    def _write_tray_icon(self):
        """OnSystemTray 的 icon 参数只收图片路径，所以先落一张 PNG。"""
        path = Path(tempfile.gettempdir()) / "AuroraEcho-tray.png"
        make_tray_pixmap().save(str(path), "PNG")
        return str(path)

    def _hide_when_ready(self):
        """加载完 + 托盘起来了，两件都齐了才收窗口——藏早了就没入口叫回来。"""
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
        if not self.isVisible():
            self.hide()
            return
        if not self._cfg["start animation"]:
            self.hide()
            return
        self._animate_opacity(self.windowOpacity(), 0.0, FADE_OUT_MS, self.hide)

    def _show_from_tray(self):
        """从托盘唤回来：从全透明淡到 0.5，而不是直接跳出来。"""
        if not self._cfg["start animation"]:
            self.setWindowOpacity(REST_OPACITY)
            self.show()
            self.raise_()
            self.activateWindow()
            return

        self.setWindowOpacity(0.0)
        self.show()
        self.raise_()
        self.activateWindow()
        self._animate_opacity(0.0, REST_OPACITY, FADE_MS)

    def _quit(self):
        """走正常退出路径：淡出后退出，app.exec() 返回后 main() 会收尾并 ollama stop。"""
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
        self._drag_origin = None

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.close()
        else:
            super().keyPressEvent(event)

    def _center_on_screen(self):
        screen = QApplication.primaryScreen()
        if screen is None:
            return
        self.move(screen.availableGeometry().center() - self.rect().center())


def unload_model():
    """退出时执行 ollama stop，把模型从显存里撤掉，不然它会按 keep_alive 空占 30 分钟。"""
    try:
        result = subprocess.run(
            ["ollama", "stop", MODEL],
            timeout=10,
            capture_output=True,
            creationflags=subprocess.CREATE_NO_WINDOW,  # 别闪一个黑框
        )
        if result.returncode == 0:
            print(f"[释放] ollama stop {MODEL}")
        else:
            print("[释放失败]", result.stderr.decode("utf-8", "replace").strip())
    except Exception as exc:
        print("[释放失败]", exc)


def main() -> int:
    # 必须在 QApplication 之前设置：2560x1600 屏上 200% 缩放不会被吃成整数倍
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    app.setFont(QFont("Microsoft YaHei UI", 10))

    window = AuroraEchoWindow()
    # 配置说不显示窗口，就别弹了，托盘照常在后台准备
    if window._cfg["start with window"]:
        window.show()
    code = app.exec()

    # 窗口关了但加载线程还在跑的话，等它一下，别让请求半路被砍
    if window._loader.isRunning():
        window._loader.wait(3000)
    unload_model()
    return code


if __name__ == "__main__":
    sys.exit(main())
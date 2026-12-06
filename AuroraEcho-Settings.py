"""AuroraEcho 设置窗口。

目前只有出场动效，控件之后再加：
  中心一颗绿点（实心核 + 半透明光环）→ 停 0.5s → 收回 → 扩张成全屏。

窗口是无边框 + 透明底，所有像素都自己画，所以扩张过程中不会有系统边框闪出来。
"""

import importlib.util
import json
import sys
from pathlib import Path

from PyQt6.QtCore import (
    QEasingCurve,
    QElapsedTimer,
    QEvent,
    QObject,
    QPointF,
    QRect,
    QRectF,
    QThread,
    QTimer,
    Qt,
    QUrl,
    pyqtProperty,
    pyqtSignal,
)
from PyQt6.QtGui import (
    QColor,
    QDesktopServices,
    QFont,
    QFontDatabase,
    QGuiApplication,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PyQt6.QtWidgets import QApplication, QGraphicsOpacityEffect, QLineEdit, QWidget

# ---------------- 可调常量 ----------------
CORE_R = 9.0  # 中心实心点半径
RING_R = 21.0  # 外面那圈半透明的半径
RING_WIDTH = 3.75  # 光环线宽
GLOW_R = 45.0  # 最外层柔光半径，不想要就设 0
DOT_BOX = 100  # 点阶段窗口的边长（要装得下柔光）

APPEAR_MS = 210  # 点弹出来
HOLD_MS = 575  # 停留 0.575 秒
RETRACT_MS = 255  # 收回
EXPAND_MS = 600  # 扩张成全屏

GREEN = QColor(74, 227, 138)  # 极光绿
BG_TOP = QColor(18, 21, 26)  # 面板渐变：上
BG_BOTTOM = QColor(9, 11, 14)  # 面板渐变：下
CORNER = 26.0  # 扩张起点的圆角，结束时收到 0

# ---------------- 条目列表 ----------------
NAV_ITEMS = [
    "启动",
    "动画",
    "AI 引擎",
    "权限",
    "高级操作",
    "唤出",
    "外观",
    "关于",
    "更新与传递优化",
]

NAV_LEFT = 96  # 列表左边距
NAV_WIDTH = 300  # 条目宽度
NAV_ITEM_H = 46  # 单条高度
NAV_ITEM_GAP = 6  # 条目间距
NAV_SLIDE = 40  # 从左边滑进来的距离
NAV_STAGGER_MS = 55  # 相邻两条的启动间隔
NAV_DUR_MS = 420  # 单条滑入时长

TEXT_FAMILY = "Microsoft YaHei UI"
TEXT_PT = 15  # 条目字号
TEXT_COLOR = QColor(201, 211, 221)  # 普通条目
TEXT_SELECTED = QColor(246, 250, 253)  # 选中条目

# 选中的底色改成浅白，绿色只留在极光本身，不然整块看着发绿、发"僵尸"
HL_BG = QColor(255, 255, 255, 22)  # 选中那块圆角底
HL_BORDER = QColor(255, 255, 255, 34)  # 选中底色的描边
HL_BAR = QColor(238, 247, 252, 210)  # 左侧指示条
HL_MOVE_MS = 260  # 选中框平滑切换的时长

# 左上角标题
TITLE_TEXT = "Aurora Echo"
TITLE_FAMILIES = ("Bahnschrift SemiBold", "Bahnschrift", "Cascadia Mono", "Consolas")
TITLE_PT = 21
TITLE_SPACING = 3.2  # 字距，机械感主要靠这个
TITLE_TOP = 92
TITLE_HEIGHT = 34
TITLE_GAP = 26  # 标题和下面第一条之间的间距
TITLE_COLOR = QColor(232, 240, 246)

# 右上角窗口按钮：只有最小化和关闭
BTN_W = 34
BTN_H = 27
BTN_GAP = 8
BTN_RADIUS = 9.0
BTN_RIGHT = 26  # 离右边
BTN_TOP = 18  # 离顶部
BTN_COLOR = QColor(228, 236, 242)
BTN_FADE_MS = 320  # 淡入时长
BTN_FADE_DELAY = 380  # 条目开始滑入之后等多久再淡出来

CLOSE_FADE_MS = 320  # 关窗前整窗淡出
MINIMIZE_FADE_MS = 280  # 最小化前整窗淡出

# ---------------- 启动页 ----------------
PAGE_X = NAV_LEFT + NAV_WIDTH + 24  # 内容区左边界（窗口坐标）
PAGE_PAD = 66  # 内容区内部左边距
PAGE_TITLE_PT = 18
ROW_TOP = TITLE_TOP + 64  # 第一行的 y
ROW_H = 66  # 带说明文字的行高
ROW_COMPACT_H = 56  # 只有标题的行高（条目多的时候用紧凑排布）
ROW_LABEL_PT = 13
ROW_DESC_PT = 9
CONTENT_W = 620  # 每行内容宽度：文字算到开关右边
PAGE_FADE_MS = 320  # 内容淡入
PAGE_FADE_OUT_MS = 220  # 内容切走时淡出
PAGE_FADE_DELAY = 240  # 条目开始滑入之后等多久内容再淡出来
PAGE_RISE = 64.0  # 进场起点：从下方这么高飘上来（像素）
PAGE_DEPTH = 0.91  # 进场起点：先"远一点"，一路推到 1.0，才有从深处来的感觉
PAGE_IN_MS = 460  # 飘升时长
PAGE_OUT_X = 150.0  # 切走时往右让开的距离
PAGE_OUT_MS = 200  # 让开时长
PAGE_ENTER_GAP = 100  # 旧页先让一点（0.1 秒），新页紧接着从下面上来

ROW_LABEL_COLOR = QColor(222, 232, 240)
ROW_DESC_COLOR = QColor(126, 139, 153)

# 开关
TOGGLE_W = 48
TOGGLE_H = 28
TOGGLE_KNOB = 22
TOGGLE_PAD = 3
TOGGLE_MS = 180  # 拨动时长
TRACK_OFF = QColor(255, 255, 255, 26)
TRACK_ON = QColor(74, 227, 138, 235)
KNOB_COLOR = QColor(248, 250, 252)

# ---------------- 配置 ----------------
CONFIG_PATH = (
    Path(__file__).resolve().with_name("config") / "startup" / "AuroraEcho.json"
)

DEFAULT_CONFIG = {
    "start with Settings": True,  # 加载完自动打开设置
    "start with window": True,  # 启动时显示主窗口
    "loading label": "正在加载...",
    "loaded label": "加载完成",
    "start animation": True,  # 开场动效
    "warm up ai": True,  # 启动时预热模型
    "auto start": False,  # 开机自启
    "stay in tray": True,  # 常驻后台
    # ---- 动画页 ----
    "animation": True,  # 总开关
    "animate startup window": True,
    "animate progress bar": True,
    "animate window fade": True,
    "animate options": True,
    "animate tabs": True,
    "animate page": True,
    "animate wake": True,
    "animate window open": True,
    "animate connect": True,
    "animate title": True,
    "animate window close": True,
    "animate minimize": True,
    "animate buttons": True,
    "animate toggles": True,
    "animate text": True,
    # ---- AI 引擎页 ----
    "ai provider": "Ollama（离线）",  # 当前用哪家
    "token limit": "8192",  # 单次最多吐多少 token（云端）
    "quota popup": True,  # 额度不够时弹窗
    "auto speak": False,  # 自动朗读回答
    "context limit": "40960",  # 上下文窗口
    "quota line": "85",  # 额度使用到这个百分比就提醒
    "api url": "http://127.0.0.1:11434",  # 接口地址（Ollama 也用它）
    "api key": "",  # 云端密钥
    "word limit": "2000",  # 本地模型的字数上限
    "model": "qwen3:8b",  # 本地要用的模型
    "timeout": "60",  # 等回答最多等多少秒
    # ---- 权限页：键名必须和 API-Engines/tools 里各工具的 PERM 对上 ----
    "tools enabled": True,  # 工具总开关
    "perm read file": True,  # 文件读取
    "perm web page": True,  # 联网看网页
    "perm web search": True,  # 联网搜索
    "perm clipboard": True,  # 剪贴板
    "perm write file": False,  # 操控本地文件（会改用户的文件，默认关）
    "perm system": False,  # 操控系统（等于把机器交出去，默认关）
}

# 启动页每一行：(配置键, 名称, 说明)
STARTUP_ITEMS = (
    ("start with Settings", "启动时打开设置", "加载完成后自动打开这个设置窗口"),
    ("start with window", "启动时显示窗口", "关掉就只留托盘，不弹主窗口"),
    ("start animation", "启动时显示动画", "关掉后直接以最终状态出现"),
    ("warm up ai", "启动时自动准备 AI", "提前把模型装进显存，第一次提问不用等"),
    ("auto start", "开机自启", "写进当前用户的注册表启动项"),
    ("stay in tray", "常驻后台", "加载完藏进托盘；关掉则加载完直接退出"),
)

# 动画页每一行：(配置键, 名称, 说明)。第一条是总开关，管住后面所有行。
ANIMATION_ITEMS = (
    ("animation", "动画总开关", "关掉之后下面的全部失效"),
    ("animate startup window", "启动动画窗口", ""),
    ("animate progress bar", "动画进度条", ""),
    ("animate window fade", "动画窗口渐变动画", ""),
    ("animate options", "选项渐变动画", ""),
    ("animate tabs", "标签页渐变动画", ""),
    ("animate page", "选项卡渐变动画", ""),
    ("animate wake", "唤醒渐变动画", ""),
    ("animate window open", "窗口开启时的渐变动画", ""),
    ("animate connect", "连接时的渐变动画", ""),
    ("animate title", "标题的渐变动画", ""),
    ("animate window close", "关闭窗口的渐变动画", ""),
    ("animate minimize", "最小化的渐变动画", ""),
    ("animate buttons", "按钮的渐变动画", ""),
    ("animate toggles", "开关的渐变动画", ""),
    ("animate text", "文本的渐变动画", ""),
)

# 权限页每一行：(配置键, 名称, 说明)。第一条是总开关。
# 配置键要和 API-Engines/tools 里各工具文件顶上的 PERM 完全一致，
# 否则模型那边永远看不到这个工具（registry 按这个键判断开没开）。
PERMISSION_ITEMS = (
    ("tools enabled", "允许调用工具", "关掉之后下面所有权限一起失效，AI 只能靠自己的知识答"),
    ("perm read file", "文件读取", "读文本文件、列目录"),
    ("perm web page", "联网看网页", "给一个链接，把正文抓下来"),
    ("perm web search", "联网搜索", "用关键词去网上搜，回来标题、链接、摘要"),
    ("perm clipboard", "剪贴板", "读当前剪贴板，或把一段文字写进去"),
    ("perm write file", "操控本地文件", "写、改、删、移动文件；开了等于把文件系统交给它"),
    ("perm system", "操控系统", "执行命令、看进程；开了等于把整台机器交出去"),
)

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "AuroraEcho"


def load_config():
    """读配置，缺键补默认，坏值丢掉——不认识的自定义键原样留着。"""
    cfg = dict(DEFAULT_CONFIG)
    try:
        raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return cfg
    except Exception as exc:
        print("[配置] 解析失败，用默认值：", exc)
        return cfg

    if not isinstance(raw, dict):
        return cfg

    for key, value in raw.items():
        default = DEFAULT_CONFIG.get(key)
        if isinstance(default, bool) and not isinstance(value, bool):
            print(f"[配置] {key} 需要 true/false，忽略 {value!r}")
            continue
        cfg[key] = value
    return cfg


def save_config(cfg):
    """先写临时文件再替换，避免写到一半断电留个半截 JSON。"""
    try:
        CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
        temp = CONFIG_PATH.with_name(CONFIG_PATH.name + ".tmp")
        temp.write_text(
            json.dumps(cfg, ensure_ascii=False, indent=4), encoding="utf-8"
        )
        temp.replace(CONFIG_PATH)
        print("[配置] 已保存", CONFIG_PATH)
        return True
    except Exception as exc:
        print("[配置] 保存失败：", exc)
        return False


def self_command():
    """开机自启要执行的那个"自己"。

    打包成 exe 之后就是 exe 本身；现在还是脚本，就直接指向 AuroraEcho.py，
    交给系统的 .py 关联去起，不再绕 pythonw.exe。
    """
    if getattr(sys, "frozen", False):
        return f'"{Path(sys.executable)}"'
    return f'"{Path(__file__).resolve().with_name("AuroraEcho.py")}"'


def set_auto_start(enabled):
    """开机自启：往 HKCU 的 Run 项里写一条命令，不需要管理员。"""
    try:
        import winreg
    except ImportError:
        print("[自启] 不是 Windows，跳过")
        return False

    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE
        ) as key:
            if enabled:
                winreg.SetValueEx(key, RUN_NAME, 0, winreg.REG_SZ, self_command())
                print("[自启] 已写入注册表：", self_command())
            else:
                try:
                    winreg.DeleteValue(key, RUN_NAME)
                    print("[自启] 已从注册表移除")
                except FileNotFoundError:
                    pass
        return True
    except Exception as exc:
        print("[自启] 写注册表失败：", exc)
        return False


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


class NavList(QWidget):
    """左侧条目列表：整块自己画，逐条从左滑入靠一个 0→1 的进度属性驱动。

    进度是线性的，每条自己算局部进度和缓动，这样错峰和曲线都在一处控制。
    """

    changed = pyqtSignal(int)  # 选中项变了

    def __init__(self, parent):
        super().__init__(parent)
        self._t = 0.0
        self._hover = -1
        self._current = 0  # 默认选中第一条
        self._anim = None
        self._hl_anim = None
        self._hl_y = 0.0  # 选中框的 y，跟着选中项滑动
        self._hl_a = 0.0  # 选中框的透明度
        self._total = NAV_STAGGER_MS * (len(NAV_ITEMS) - 1) + NAV_DUR_MS
        self._title_family = self._pick_family(TITLE_FAMILIES, "Bahnschrift")
        self._top = TITLE_TOP + TITLE_HEIGHT + TITLE_GAP  # 不再居中，顶着标题往下排
        self._hl_y = float(self._row_top(self._current))
        self.setMouseTracking(True)

    @staticmethod
    def _pick_family(candidates, fallback):
        """挑第一个本机装了的字体，一个都没有就用 fallback 让系统去替。"""
        families = set(QFontDatabase.families())
        for name in candidates:
            if name in families:
                return name
        return fallback

    # ---------------- 动画属性 ----------------
    @pyqtProperty(float)
    def progress(self):
        return self._t

    @progress.setter
    def progress(self, value):
        self._t = value
        self.update()

    @pyqtProperty(float)
    def hlY(self):
        return self._hl_y

    @hlY.setter
    def hlY(self, value):
        self._hl_y = value
        self.update()

    @pyqtProperty(float)
    def hlA(self):
        return self._hl_a

    @hlA.setter
    def hlA(self, value):
        self._hl_a = value
        self.update()

    def start(self):
        self._anim = Motion(
            self, lambda v: setattr(self, "progress", v), self._total
        ).start()
        QTimer.singleShot(220, self._fade_in_highlight)

    def _fade_in_highlight(self):
        self._hl_anim = Motion(
            self, lambda v: setattr(self, "hlA", v), 300, QEasingCurve.Type.OutCubic
        ).start()

    # ---------------- 命中测试 ----------------
    def _row_top(self, index):
        return self._top + index * (NAV_ITEM_H + NAV_ITEM_GAP)

    def _row_rect(self, index, dx=0.0):
        return QRectF(NAV_LEFT + dx, self._row_top(index), NAV_WIDTH, NAV_ITEM_H)

    def _eased_at(self, index, elapsed):
        """某一行的滑入进度（0~1，已缓动）。"""
        local = (elapsed - index * NAV_STAGGER_MS) / NAV_DUR_MS
        local = 0.0 if local < 0 else (1.0 if local > 1 else local)
        return 1.0 - (1.0 - local) ** 3  # OutCubic

    def _index_at(self, pos):
        for i in range(len(NAV_ITEMS)):
            if self._row_rect(i).contains(QPointF(pos)):
                return i
        return -1

    def mouseMoveEvent(self, event):
        index = self._index_at(event.position())
        if index != self._hover:
            self._hover = index
            self.setCursor(
                Qt.CursorShape.PointingHandCursor
                if index >= 0
                else Qt.CursorShape.ArrowCursor
            )
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        self._hover = -1
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        index = self._index_at(event.position())
        if index >= 0:
            self._select(index)
        super().mousePressEvent(event)

    def _select(self, index):
        """选中框平滑滑到新位置，不是瞬移。"""
        if index == self._current:
            return
        self._current = index
        start_y = self._hl_y
        end_y = float(self._row_top(index))
        self._hl_anim = Motion(
            self,
            lambda v: setattr(self, "hlY", start_y + (end_y - start_y) * v),
            HL_MOVE_MS,
            QEasingCurve.Type.OutCubic,
        ).start()
        self.changed.emit(index)

    # ---------------- 绘制 ----------------
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        elapsed = self._t * self._total

        self._paint_title(painter, elapsed)
        self._paint_highlight(painter, elapsed)
        self._paint_rows(painter, elapsed)
        painter.setOpacity(1.0)

    def _paint_title(self, painter, elapsed):
        alpha = min(1.0, elapsed / 320.0)
        if alpha <= 0:
            return
        font = QFont(self._title_family, TITLE_PT)
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, TITLE_SPACING)
        painter.setFont(font)
        painter.setOpacity(alpha)
        painter.setPen(TITLE_COLOR)
        painter.drawText(
            QRectF(NAV_LEFT, TITLE_TOP, NAV_WIDTH * 2, TITLE_HEIGHT),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            TITLE_TEXT,
        )

    def _paint_highlight(self, painter, elapsed):
        if self._current < 0 or self._hl_a <= 0.01:
            return
        dx = -NAV_SLIDE * (1.0 - self._eased_at(self._current, elapsed))
        rect = QRectF(NAV_LEFT + dx, self._hl_y, NAV_WIDTH, NAV_ITEM_H)

        painter.setOpacity(self._hl_a)
        painter.setPen(QPen(HL_BORDER, 1.0))
        painter.setBrush(HL_BG)
        painter.drawRoundedRect(rect, 12, 12)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(HL_BAR)
        painter.drawRoundedRect(
            QRectF(rect.left() + 7, rect.top() + 15, 3, NAV_ITEM_H - 30), 1.5, 1.5
        )

    def _paint_rows(self, painter, elapsed):
        painter.setFont(QFont(TEXT_FAMILY, TEXT_PT))
        for i, name in enumerate(NAV_ITEMS):
            eased = self._eased_at(i, elapsed)
            if eased <= 0:
                continue
            rect = self._row_rect(i, -NAV_SLIDE * (1.0 - eased))

            painter.setOpacity(eased)
            if i == self._hover and i != self._current:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(255, 255, 255, 12))
                painter.drawRoundedRect(rect, 12, 12)

            painter.setPen(TEXT_SELECTED if i == self._current else TEXT_COLOR)
            painter.drawText(
                rect.adjusted(24, 0, -12, 0),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                name,
            )


class WindowButtons(QWidget):
    """右上角窗口按钮：只有最小化和关闭，图标自己画，不依赖字体。"""

    def __init__(self, parent, on_minimize=None, on_close=None):
        super().__init__(parent)
        self._alpha = 0.0
        self._hover = -1
        self._anim = None
        self._on_minimize = on_minimize
        self._on_close = on_close
        self.setFixedSize(BTN_W * 2 + BTN_GAP, BTN_H)
        self.setMouseTracking(True)

    @pyqtProperty(float)
    def fade(self):
        return self._alpha

    @fade.setter
    def fade(self, value):
        self._alpha = value
        self.update()

    def fade_in(self):
        self._anim = Motion(
            self, lambda v: setattr(self, "fade", v), BTN_FADE_MS, QEasingCurve.Type.OutCubic
        ).start()

    def _index_at(self, pos):
        if pos.y() < 0 or pos.y() > BTN_H:
            return -1
        for i in range(2):
            left = i * (BTN_W + BTN_GAP)
            if left <= pos.x() <= left + BTN_W:
                return i
        return -1

    def mouseMoveEvent(self, event):
        index = self._index_at(event.position())
        if index != self._hover:
            self._hover = index
            self.setCursor(
                Qt.CursorShape.PointingHandCursor
                if index >= 0
                else Qt.CursorShape.ArrowCursor
            )
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        self._hover = -1
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        index = self._index_at(event.position())
        if index == 0 and self._on_minimize:
            self._on_minimize()
        elif index == 1 and self._on_close:
            self._on_close()
        super().mousePressEvent(event)

    def paintEvent(self, event):
        if self._alpha <= 0.01:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setOpacity(self._alpha)

        for i in range(2):
            rect = QRectF(i * (BTN_W + BTN_GAP), 0, BTN_W, BTN_H)
            if i == self._hover:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(255, 255, 255, 26))
                painter.drawRoundedRect(rect, BTN_RADIUS, BTN_RADIUS)

            color = QColor(BTN_COLOR)
            color.setAlpha(235 if i == self._hover else 150)
            pen = QPen(color, 1.7)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)

            cx, cy = rect.center().x(), rect.center().y()
            if i == 0:  # 最小化：一根横线
                painter.drawLine(QPointF(cx - 6, cy), QPointF(cx + 6, cy))
            else:  # 关闭：一个叉
                painter.drawLine(QPointF(cx - 4.5, cy - 4.5), QPointF(cx + 4.5, cy + 4.5))
                painter.drawLine(QPointF(cx + 4.5, cy - 4.5), QPointF(cx - 4.5, cy + 4.5))


class Toggle(QWidget):
    """开关：轨道颜色和滑块位置都跟着一个 0~1 的值走，拨一下是滑过去而不是闪过去。"""

    toggled = pyqtSignal(bool)

    def __init__(self, checked=False, parent=None):
        super().__init__(parent)
        self._checked = bool(checked)
        self._pos = 1.0 if checked else 0.0
        self._anim = None
        self.resize(TOGGLE_W, TOGGLE_H)  # 不锁死尺寸，页面进场缩放时才跟得上
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    @pyqtProperty(float)
    def knob(self):
        return self._pos

    @knob.setter
    def knob(self, value):
        self._pos = value
        self.update()

    def isChecked(self):
        return self._checked

    def setChecked(self, checked, notify=True):
        checked = bool(checked)
        if checked == self._checked:
            return
        self._checked = checked
        start = self._pos
        end = 1.0 if checked else 0.0
        self._anim = Motion(
            self,
            lambda v: setattr(self, "knob", start + (end - start) * v),
            TOGGLE_MS,
            QEasingCurve.Type.OutCubic,
        ).start()
        if notify:
            self.toggled.emit(checked)

    def mousePressEvent(self, event):
        if not self.isEnabled():
            return
        if event.button() == Qt.MouseButton.LeftButton:
            self.setChecked(not self._checked)
        super().mousePressEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        # 按自身实际宽度等比画：页面缩到 0.96 时这整颗跟着一起小，而不是被拉扁
        scale = max(0.01, self.width() / TOGGLE_W)
        painter.scale(scale, scale)
        if not self.isEnabled():
            painter.setOpacity(0.3)  # 被总开关禁掉时整颗暗淡下去

        t = self._pos
        track = QColor(
            int(TRACK_OFF.red() + (TRACK_ON.red() - TRACK_OFF.red()) * t),
            int(TRACK_OFF.green() + (TRACK_ON.green() - TRACK_OFF.green()) * t),
            int(TRACK_OFF.blue() + (TRACK_ON.blue() - TRACK_OFF.blue()) * t),
            int(TRACK_OFF.alpha() + (TRACK_ON.alpha() - TRACK_OFF.alpha()) * t),
        )
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(track)
        painter.drawRoundedRect(QRectF(0, 0, TOGGLE_W, TOGGLE_H), TOGGLE_H / 2, TOGGLE_H / 2)

        travel = TOGGLE_W - TOGGLE_KNOB - TOGGLE_PAD * 2
        x = TOGGLE_PAD + travel * t
        painter.setBrush(KNOB_COLOR)
        painter.drawEllipse(QRectF(x, TOGGLE_PAD, TOGGLE_KNOB, TOGGLE_KNOB))


class BasePage(QWidget):
    """所有内容页的底子：进场/退场的位移+缩放+淡入淡出，加上子控件坐标换算。

    子类把控件登记进 self._movers（名字 → (控件, x, y, w, h)），
    再实现 paintEvent 里调 _begin_paint / _paint_title，
    剩下的飘升、推近、淡入都由这里统一驱动，几页共用同一套手感。
    """

    def __init__(self, parent, title):
        super().__init__(parent)
        self._title = title
        self._movers = {}  # 名字 → (控件, 基准 x, y, w, h)
        self._anim = None
        # 进场/退场用的三个量：横向让位、向上飘、纵深缩放
        self._shift_x = 0.0
        self._rise = 0.0
        self._depth = 1.0

        # 整页套一层透明度效果：文字和里面的控件一起淡，不会字没了控件还杵着
        self._fx = QGraphicsOpacityEffect(self)
        self._fx.setOpacity(0.0)
        self.setGraphicsEffect(self._fx)

    # ---------------- 坐标换算 ----------------
    def _content_width(self):
        """内容宽度跟着窗口走：宽屏上用满 CONTENT_W，窄了就往里收。"""
        return max(240, min(CONTENT_W, self.width() - PAGE_PAD * 2))

    def _place(self, x, y, w, h):
        """把内容坐标换算成窗口坐标：缩放到 depth 再叠加飘升和让位。"""
        px, py = self.width() / 2, self.height() / 2
        s = self._depth
        return QRect(
            int(round(px + (x - px) * s + self._shift_x)),
            int(round(py + (y - py) * s + self._rise)),
            max(1, int(round(w * s))),
            max(1, int(round(h * s))),
        )

    def _relayout(self):
        """按登记好的基准坐标把控件摆一遍；动画每帧都会调它。"""
        for widget, x, y, w, h in self._movers.values():
            widget.setGeometry(self._place(x, y, w, h))

    def _set_motion(self, shift_x=None, rise=None, depth=None):
        """三个量任一变化都重排控件，再重绘文字，保证整页同一条轨迹。"""
        if shift_x is not None:
            self._shift_x = shift_x
        if rise is not None:
            self._rise = rise
        if depth is not None:
            self._depth = depth
        self._relayout()
        self.update()

    def resizeEvent(self, event):
        self._relayout()
        super().resizeEvent(event)

    # ---------------- 透明度 / 进出场 ----------------
    @pyqtProperty(float)
    def fade(self):
        return self._fx.opacity()

    @fade.setter
    def fade(self, value):
        self._fx.setOpacity(value)  # 整页套了透明度效果，字和控件一起淡

    def _stop_anim(self):
        """停下上一段动画（高帧率驱动，直接掐定时器就行）。"""
        if self._anim is None:
            return
        self._anim.stop()
        self._anim = None

    def fade_in(self):
        """进场：从右下方稍远处飘上来，一边飘一边从透明到实。"""
        self._stop_anim()
        self.show()
        self._set_motion(shift_x=0.0, rise=PAGE_RISE, depth=PAGE_DEPTH)
        self.fade = 0.0
        self._anim = Motion(
            self, self._apply_in, PAGE_IN_MS, QEasingCurve.Type.OutCubic
        ).start()

    def _apply_in(self, t):
        """t 0→1：高度落到位、纵深推到 1、透明度前段就追上来。"""
        self._set_motion(rise=PAGE_RISE * (1.0 - t), depth=PAGE_DEPTH + (1.0 - PAGE_DEPTH) * t)
        self.fade = min(1.0, t * 1.3)

    def fade_out(self):
        """退场：整页往右让开并淡掉，给下一张腾地方。"""
        self._stop_anim()
        if self._fx.opacity() <= 0.01:
            self.hide()
            self._set_motion(shift_x=0.0, rise=0.0, depth=1.0)
            return
        alpha0, shift0, rise0 = self._fx.opacity(), self._shift_x, self._rise

        def frame(t):
            self._set_motion(
                shift_x=shift0 + (PAGE_OUT_X - shift0) * t, rise=rise0 * (1.0 - t)
            )
            self.fade = alpha0 * max(0.0, 1.0 - t) ** 1.3

        self._anim = Motion(
            self, frame, PAGE_OUT_MS, QEasingCurve.Type.OutQuad, self._hide_if_faded
        ).start()

    def _hide_if_faded(self):
        """淡到 0 才藏；中途又被叫回来的话就别藏了。"""
        if self._fx.opacity() <= 0.01:
            self.hide()
            self._set_motion(shift_x=0.0, rise=0.0, depth=1.0)  # 归位，下次进场从头开始

    # ---------------- 绘制辅助 ----------------
    def _begin_paint(self, painter):
        """施加和控件同一套变换，文字才跟控件走同一条轨迹。"""
        if self._shift_x or self._rise or self._depth != 1.0:
            px, py = self.width() / 2, self.height() / 2
            painter.translate(self._shift_x, self._rise)
            painter.translate(px, py)
            painter.scale(self._depth, self._depth)
            painter.translate(-px, -py)

    def _paint_title(self, painter):
        font = QFont(TEXT_FAMILY, PAGE_TITLE_PT)
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.2)
        painter.setFont(font)
        painter.setPen(TITLE_COLOR)
        painter.drawText(
            QRectF(PAGE_PAD, TITLE_TOP, CONTENT_W, TITLE_HEIGHT),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self._title,
        )


class SettingsPage(BasePage):
    """一页设置：标题 + 若干行开关；给了总开关的话，总开关一关下面全灰。"""

    def __init__(
        self,
        parent,
        title,
        items,
        cfg,
        on_change,
        master_key=None,
        compact=False,
        note="",
    ):
        super().__init__(parent, title)
        self._items = items
        self._cfg = cfg
        self._on_change = on_change
        self._master = master_key  # 总开关的键，其余行听它的
        self._row_h = ROW_COMPACT_H if compact else ROW_H
        self._note = note  # 列表底下那行小字，没有就不画
        self._toggles = {}

        for key, _, _ in items:
            toggle = Toggle(bool(cfg.get(key, False)), self)
            toggle.toggled.connect(lambda value, k=key: self._on_toggle(k, value))
            self._toggles[key] = toggle
            self._movers[key] = (toggle, 0, 0, TOGGLE_W, TOGGLE_H)
        self._relayout()
        self._refresh_enabled()

    def _relayout(self):
        """开关贴右：每行都靠内容区右边，纵向按行号排。"""
        width = self._content_width()
        for i, (key, _, _) in enumerate(self._items):
            x = PAGE_PAD + width - TOGGLE_W
            y = ROW_TOP + i * self._row_h + (self._row_h - TOGGLE_H) // 2
            self._movers[key] = (self._toggles[key], x, y, TOGGLE_W, TOGGLE_H)
        super()._relayout()

    def _refresh_enabled(self):
        """总开关关掉：下面所有行直接灰掉，连点都点不动。"""
        master_on = True
        if self._master is not None:
            master_on = bool(self._cfg.get(self._master, True))
        for key, toggle in self._toggles.items():
            toggle.setEnabled(True if key == self._master else master_on)
        self.update()

    def _on_toggle(self, key, value):
        self._cfg[key] = value
        if key == self._master:
            self._refresh_enabled()  # 总开关拨动，立刻处理下面那堆的可用状态
        self._on_change(key, value)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        self._begin_paint(painter)
        self._paint_title(painter)

        label_font = QFont(TEXT_FAMILY, ROW_LABEL_PT)
        desc_font = QFont(TEXT_FAMILY, ROW_DESC_PT)
        width = self._content_width() - TOGGLE_W - 24
        centered = (self._row_h - 24) / 2  # 没有说明文字的行，标题竖直居中

        for i, (key, name, desc) in enumerate(self._items):
            top = ROW_TOP + i * self._row_h
            usable = self._toggles[key].isEnabled()

            label_color = QColor(ROW_LABEL_COLOR)
            if not usable:
                label_color.setAlpha(88)  # 灰掉
            painter.setFont(label_font)
            painter.setPen(label_color)
            painter.drawText(
                QRectF(PAGE_PAD, top + (10 if desc else centered), width, 24),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                name,
            )

            if desc:
                desc_color = QColor(ROW_DESC_COLOR)
                if not usable:
                    desc_color.setAlpha(64)
                painter.setFont(desc_font)
                painter.setPen(desc_color)
                painter.drawText(
                    QRectF(PAGE_PAD, top + 34, width, 20),
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                    desc,
                )

        if self._note:
            # 落在最后一行底下，淡一点，只当提示不当正文
            painter.setFont(QFont(TEXT_FAMILY, 9))
            painter.setPen(QColor(126, 139, 153, 150))
            painter.drawText(
                QRectF(PAGE_PAD, ROW_TOP + len(self._items) * self._row_h + 6, width + 24, 22),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                self._note,
            )


# ---------------- AI 引擎页 ----------------
ENGINE_PROVIDERS = (
    "Ollama（离线）",
    "OpenAI",
    "Claude",
    "Qwen",
    "Kimi",
    "DeepSeek",
    "豆包",
    "自定义",
)
ENGINE_ROW_H = 58  # 每行高度
FIELD_W = 260  # 输入框宽度
CHOICE_W = 240  # 选择器宽度
SHOP_ROW_H = 44  # 货架单行高度
SHOP_HEAD_GAP = 34  # "模型商店"标题到第一行的距离
ENGINE_ROOT = Path(__file__).resolve().parent  # 仓库根
ENGINES_DIR = ENGINE_ROOT / "API-Engines"

# 探测还没回来时先拿这份垫着，摸到真实清单后会被覆盖
_FALLBACK_CATALOG = (
    ("qwen2.5:4b", 2.6, "轻快，日常够用"),
    ("qwen3:4b", 2.6, "新一点的 4B，会思考"),
    ("qwen2.5:7b", 4.7, "综合最稳的 7B"),
    ("qwen3:8b", 5.2, "当前默认，思考型"),
    ("deepseek-r1:8b", 5.2, "推理见长的 8B"),
    ("llama3.2:3b", 2.0, "最小，跑得飞快"),
    ("gemma3:4b", 3.3, "谷歌系，文风克制"),
    ("deepseek-r1:1.5b", 1.1, "应急用，显存再紧也能塞"),
)

# 货架第一行：不是模型，体积写 -1 表示"点了开官网"
_OLLAMA_LINK = ("Ollama 下载链接", -1.0, "还没装就先装它，装完回来自动连")


def load_engine_module(rel_path, name):
    """按路径装模块：文件名带减号，import 语句装不了，只能这么拿。

    装过的留在 sys.modules 里，第二次直接取，避免重复执行顶层的活。
    """
    if name in sys.modules:
        return sys.modules[name]
    path = ENGINE_ROOT / rel_path
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


class Field(QLineEdit):
    """一行输入：透明底、一条下划线，跟整页同色系，不抢眼。"""

    def __init__(self, text, on_done, parent):
        super().__init__(parent)
        self.setText(text)
        self.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.setFont(QFont(TEXT_FAMILY, 10))
        self.setStyleSheet(
            "QLineEdit{background:transparent;border:none;"
            "border-bottom:1px solid rgba(255,255,255,34);"
            "color:#DEE8F0;padding:2px 4px;"
            "selection-background-color:rgba(74,227,138,90);}"
            "QLineEdit:focus{border-bottom:1px solid rgba(74,227,138,190);}"
        )
        self._on_done = on_done
        self.editingFinished.connect(lambda: self._on_done(self.text(), self))


class Choice(QWidget):
    """一个值的显示框，点了往外喊一声，由页面去开下拉。"""

    clicked = pyqtSignal()

    def __init__(self, text, parent):
        super().__init__(parent)
        self._text = text
        self._hover = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)

    def setText(self, text):
        self._text = text
        self.update()

    def enterEvent(self, event):
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(0.5, 1, self.width() - 1, self.height() - 2)
        painter.setPen(QPen(QColor(255, 255, 255, 40 if self._hover else 26), 1))
        painter.setBrush(QColor(255, 255, 255, 18 if self._hover else 10))
        painter.drawRoundedRect(rect, 8, 8)

        painter.setFont(QFont(TEXT_FAMILY, 10))
        painter.setPen(QColor(222, 232, 240))
        painter.drawText(
            rect.adjusted(12, 0, -26, 0),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self._text,
        )

        # 右边一个小 v，别用字体里的箭头，免得不同机器画出来不一样
        cx = rect.right() - 13
        cy = rect.center().y()
        painter.setPen(QPen(QColor(190, 202, 212, 210), 1.4))
        painter.drawLine(QPointF(cx - 4, cy - 2), QPointF(cx, cy + 2))
        painter.drawLine(QPointF(cx, cy + 2), QPointF(cx + 4, cy - 2))


class Popup(QWidget):
    """下拉选择：铺满整窗盖一层很淡的暗，卡片贴着控件往下展开。"""

    picked = pyqtSignal(int)

    def __init__(self, parent, options, current, anchor):
        super().__init__(parent)
        self.setGeometry(parent.rect())
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self.setMouseTracking(True)
        self._options = list(options)
        self._current = current
        self._hover = -1
        self._alpha = 0.0
        self._closing = False

        row_h = 36
        width = max(230, anchor.width())
        height = row_h * len(self._options) + 14
        x = min(max(8, anchor.right() - width), max(8, parent.width() - width - 8))
        y = anchor.bottom() + 6
        if y + height > parent.height() - 10:
            y = max(10, anchor.top() - height - 6)
        self._card = QRect(x, y, width, height)
        self._row_h = row_h

        self.show()
        self.raise_()
        self._anim = Motion(self, self._set_alpha, 150, QEasingCurve.Type.OutCubic).start()

    def _set_alpha(self, value):
        self._alpha = value
        self.update()

    def _index_at(self, pos):
        if not QRectF(self._card).contains(pos):  # QRect 只吃整数点，鼠标给的是浮点
            return -1
        inner = pos.y() - self._card.y() - 7
        if inner < 0:
            return -1
        index = int(inner // self._row_h)
        return index if 0 <= index < len(self._options) else -1

    def mouseMoveEvent(self, event):
        index = self._index_at(event.position())
        if index != self._hover:
            self._hover = index
            self.update()
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event):
        index = self._index_at(event.position())
        if index >= 0:
            self.picked.emit(index)
        self.close()

    def close(self):
        """淡出去再删，别"啪"一下没了。"""
        if self._closing:
            return
        self._closing = True
        if self._anim is not None:
            self._anim.stop()
        Motion(self, lambda v: self._set_alpha(1.0 - v), 110, QEasingCurve.Type.InCubic, self.deleteLater).start()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setOpacity(self._alpha)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(6, 10, 14, 120))  # 一层很淡的暗，把注意力压在卡片上
        painter.drawRect(self.rect())

        painter.setBrush(QColor(24, 30, 37, 248))
        painter.setPen(QPen(QColor(255, 255, 255, 30), 1))
        painter.drawRoundedRect(QRectF(self._card).adjusted(0.5, 0.5, -0.5, -0.5), 10, 10)

        painter.setFont(QFont(TEXT_FAMILY, 10))
        for i, text in enumerate(self._options):
            row = QRectF(
                self._card.x() + 5,
                self._card.y() + 7 + i * self._row_h,
                self._card.width() - 10,
                self._row_h,
            )
            if i == self._hover:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(255, 255, 255, 20))
                painter.drawRoundedRect(row, 7, 7)
            painter.setPen(QColor(240, 246, 251) if i == self._current else QColor(198, 209, 219))
            painter.drawText(
                row.adjusted(12, 0, -12, 0),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                text,
            )


class ModelShop(QWidget):
    """模型货架：显存够的能装，不够的灰着；正在下载的那行变成进度条。"""

    def __init__(self, parent, catalog, on_pick):
        super().__init__(parent)
        self._catalog = list(catalog)  # (名字, 体积 GB, 一句话)
        self._installed = set()
        self._usable = 0.0
        self._vram = 0.0
        self._pulling = ""
        self._percent = 0.0
        self._status = ""
        self._error = ""
        self._on_pick = on_pick
        self._hover = -1
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.ArrowCursor)

    def set_state(self, installed=None, usable=None, vram=None):
        if installed is not None:
            self._installed = set(installed)
        if usable is not None:
            self._usable = usable
        if vram is not None:
            self._vram = vram
        self.update()

    def set_progress(self, model, percent, status, error="", done=False):
        self._pulling = "" if done else model
        self._percent = percent
        self._status = status
        self._error = error
        self.update()

    def fits(self, size):
        """摸不到显存就一律放行，让用户自己决定。"""
        if not self._vram:
            return True
        return size <= self._usable

    def _state_of(self, name, size):
        if size < 0:
            return "打开"  # 不是模型，是官网链接那一行
        if name in self._installed:
            return "已安装"
        if not self.fits(size):
            return "显存不足"
        return "下载"

    def _index_at(self, pos):
        index = int(pos.y() // SHOP_ROW_H)
        return index if 0 <= index < len(self._catalog) else -1

    def mouseMoveEvent(self, event):
        index = self._index_at(event.position())
        if index != self._hover:
            self._hover = index
            label = self._state_of(self._catalog[index][0], self._catalog[index][1]) if index >= 0 else ""
            self.setCursor(
                Qt.CursorShape.PointingHandCursor
                if index >= 0 and label != "显存不足"
                else Qt.CursorShape.ArrowCursor
            )
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        self._hover = -1
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        index = self._index_at(event.position())
        if index >= 0 and event.button() == Qt.MouseButton.LeftButton:
            name, size, _ = self._catalog[index]
            if size < 0:
                QDesktopServices.openUrl(QUrl("https://ollama.com/download"))
            elif self._state_of(name, size) != "显存不足":
                self._on_pick(name)
        super().mousePressEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setFont(QFont(TEXT_FAMILY, 10))

        for i, (name, size, note) in enumerate(self._catalog):
            top = i * SHOP_ROW_H
            row = QRectF(0, top + 2, self.width(), SHOP_ROW_H - 6)
            state = self._state_of(name, size)
            usable = state != "显存不足"
            busy = self._pulling == name

            if i == self._hover and usable:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(255, 255, 255, 16))
                painter.drawRoundedRect(row, 9, 9)

            name_color = QColor(232, 240, 246) if usable else QColor(232, 240, 246, 70)
            painter.setPen(name_color)
            painter.drawText(
                row.adjusted(10, 0, 0, 0),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                name,
            )
            painter.setPen(QColor(126, 139, 153, 200 if usable else 90))
            painter.setFont(QFont(TEXT_FAMILY, 8))
            painter.drawText(
                row.adjusted(150, 0, 0, 0),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                note if size < 0 else f"{size:.1f}G · {note}",
            )
            painter.setFont(QFont(TEXT_FAMILY, 9))

            if busy:
                # 下载中：右侧写百分比，行底下一根细进度条
                painter.setPen(QColor(74, 227, 138, 235))
                painter.drawText(
                    row.adjusted(0, 0, -12, 0),
                    Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                    f"{self._percent:.0f}%",
                )
                track = QRectF(0, row.bottom() - 3, self.width(), 3)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(255, 255, 255, 24))
                painter.drawRoundedRect(track, 2, 2)
                painter.setBrush(QColor(74, 227, 138, 220))
                painter.drawRoundedRect(
                    QRectF(track.x(), track.y(), track.width() * min(1.0, self._percent / 100.0), 3), 2, 2
                )
            else:
                color = {
                    "已安装": QColor(74, 227, 138, 200),
                    "显存不足": QColor(198, 209, 219, 80),
                    "下载": QColor(198, 209, 219, 170 if i == self._hover else 130),
                    "打开": QColor(150, 214, 255, 190),
                }[state]
                painter.setPen(color)
                painter.drawText(
                    row.adjusted(0, 0, -12, 0),
                    Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                    state,
                )

        if self._error:
            painter.setFont(QFont(TEXT_FAMILY, 8))
            painter.setPen(QColor(238, 160, 120, 220))
            painter.drawText(
                QRectF(0, len(self._catalog) * SHOP_ROW_H + 2, self.width(), 20),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                self._error[:60],
            )


class EngineProbe(QThread):
    """摸机器：显存、Ollama 在不在、装了哪些模型、货架清单。

    这些东西一个都不能在 UI 线程里等（nvidia-smi 要一两百毫秒，
    /api/tags 没起来还会卡超时），所以整块丢进线程，回来一次性交账。
    """

    ready = pyqtSignal(dict)

    def run(self):
        info = {"vram": 0.0, "usable": 0.0, "alive": False, "installed": [], "catalog": [], "error": ""}
        try:
            sysinfo = load_engine_module("API-Engines/download-ai/system-info.py", "ae_system_info")
            puller = load_engine_module("API-Engines/download-ai/pull-model.py", "ae_pull_model")
            info["vram"] = sysinfo.vram_total_gb()
            info["usable"] = sysinfo.usable_gb()
            info["catalog"] = list(sysinfo.CATALOG)
            info["alive"] = puller.alive()
            if info["alive"]:
                info["installed"] = puller.installed_models()
        except Exception as e:
            info["error"] = f"探测失败：{e}"
        self.ready.emit(info)


class EnginePull(QThread):
    """下载线程：只负责把模型拉下来，进度由 pull-model.py 写进 state.py。"""

    def __init__(self, model, parent=None):
        super().__init__(parent)
        self._model = model

    def run(self):
        try:
            puller = load_engine_module("API-Engines/download-ai/pull-model.py", "ae_pull_model")
            puller.pull(self._model)
        except Exception as e:
            state = load_engine_module("API-Engines/state.py", "state")
            state.finish_pull(f"下载失败：{e}")


class EnginePage(BasePage):
    """AI 引擎页：换服务商就换一整套行。

    云端那家：给地址、给 key、给各种上限；
    Ollama 这家：给地址、字数、模型选择，下面再摆一个能直接下载的货架。
    """

    def __init__(self, parent, cfg, on_change, window=None):
        super().__init__(parent, "AI 引擎")
        self._cfg = cfg
        self._save_cb = on_change  # 真正落盘的那个回调
        self._on_change = self._apply_change  # 写配置 + 换家就重排
        self._win = window
        self._fields = {}
        self._choices = {}
        self._toggles = {}
        self._shop = None
        self._rows = []
        self._probe = None
        self._pull = None
        self._want_model = ""
        self._info = {}

        self._poll = QTimer(self)
        self._poll.setInterval(80)  # 进度台每 80ms 看一次，够顺了
        self._poll.timeout.connect(self._read_progress)

        self._build()

    # ---------------- 构建 ----------------
    def _provider(self):
        return self._cfg.get("ai provider", ENGINE_PROVIDERS[0])

    def _is_local(self):
        return self._provider() == ENGINE_PROVIDERS[0]

    def _rows_spec(self):
        if self._is_local():
            return [
                ("choice", "ai provider", "AI 服务端", "本地跑，不联网也不花钱"),
                ("field", "api url", "接口地址", "Ollama 默认 127.0.0.1:11434"),
                ("field", "word limit", "字数限制", "一次最多回多少字"),
                ("choice", "model", "模型选择", "下面下载完会自动选上"),
                ("field", "timeout", "超时时间", "秒"),
            ]
        return [
            ("choice", "ai provider", "AI 服务端", "选的这家决定下面这些项"),
            ("field", "token limit", "Token 限制", "单次回答最多多少 token"),
            ("toggle", "quota popup", "额度不够时弹窗提示", "快用完先提醒，别等断在半路"),
            ("toggle", "auto speak", "自动朗读", "回答出来直接念"),
            ("field", "context limit", "上下文限制", "一次能带多少 token 的历史"),
            ("field", "quota line", "额度临界限", "用量到了这个百分比就弹窗"),
            ("field", "api url", "接口地址", "留空就用这家默认的"),
            ("field", "api key", "API Key", "只存在本机配置里"),
            ("field", "timeout", "超时时间", "秒"),
        ]

    def _model_options(self):
        installed = list(self._info.get("installed") or [])
        if installed:
            return installed
        return [name for name, _, _ in self._info.get("catalog") or []]

    def _build(self):
        for child in self.children():
            if isinstance(child, QWidget):
                child.hide()
                child.deleteLater()
        self._fields.clear()
        self._choices.clear()
        self._toggles.clear()
        self._movers.clear()
        self._rows = []
        self._shop = None

        y = ROW_TOP
        for kind, key, label, desc in self._rows_spec():
            self._rows.append((kind, key, label, desc, y))
            if kind == "choice":
                text = self._cfg.get(key, "")
                if key == "model":
                    text = self._cfg.get("model", text)
                widget = Choice(str(text), self)
                widget.clicked.connect(lambda k=key: self._open_choice(k))
                self._choices[key] = widget
                self._movers[key] = (widget, 0, y + 12, CHOICE_W, 30)
            elif kind == "field":
                widget = Field(str(self._cfg.get(key, "")), lambda t, w, k=key: self._save_field(k, t), self)
                self._fields[key] = widget
                self._movers[key] = (widget, 0, y + 14, FIELD_W, 26)
            else:
                widget = Toggle(bool(self._cfg.get(key, False)), self)
                widget.toggled.connect(lambda v, k=key: self._save_toggle(k, v))
                self._toggles[key] = widget
                self._movers[key] = (widget, 0, y + (ENGINE_ROW_H - TOGGLE_H) // 2, TOGGLE_W, TOGGLE_H)
            y += ENGINE_ROW_H

        if self._is_local():
            self._shop_top = y + 12
            catalog = [_OLLAMA_LINK] + (
                self._info.get("catalog")
                or [(name, size, note) for name, size, note in _FALLBACK_CATALOG]
            )
            self._shop = ModelShop(self, catalog, self._shop_pick)
            self._movers["shop"] = (
                self._shop,
                0,
                self._shop_top + SHOP_HEAD_GAP,
                0,
                SHOP_ROW_H * len(catalog),
            )
            self._shop.set_state(
                installed=self._info.get("installed") or [],
                usable=self._info.get("usable", 0.0),
                vram=self._info.get("vram", 0.0),
            )
        else:
            self._shop_top = 0

        self._relayout()
        # 页面已经显示着的时候重建（换服务商），新控件得自己 show 一下才出来
        for widget in (
            list(self._fields.values())
            + list(self._choices.values())
            + list(self._toggles.values())
            + ([self._shop] if self._shop is not None else [])
        ):
            widget.show()
        if self._is_local() and not self._info:
            self._probe_now()

    def _relayout(self):
        """控件贴右，货架占满内容宽度。"""
        width = self._content_width()
        for key, (widget, x, y, w, h) in list(self._movers.items()):
            if key == "shop":
                self._movers[key] = (widget, PAGE_PAD, y, width, h)
            else:
                self._movers[key] = (widget, PAGE_PAD + width - w, y, w, h)
        super()._relayout()

    # ---------------- 写入 ----------------
    def _apply_change(self, key, value):
        """所有改动都走这里：先落盘，换服务商就整页重排。"""
        self._cfg[key] = value
        self._save_cb(key, value)
        if key == "ai provider":
            self._build()

    def _save_field(self, key, text):
        self._cfg[key] = text.strip()
        self._on_change(key, self._cfg[key])

    def _save_toggle(self, key, value):
        self._cfg[key] = value
        self._on_change(key, value)

    # ---------------- 下拉 ----------------
    def _open_choice(self, key):
        widget = self._choices.get(key)
        if widget is None or self._win is None:
            return
        options = ENGINE_PROVIDERS if key == "ai provider" else self._model_options()
        if not options:
            return
        current = (
            ENGINE_PROVIDERS.index(self._provider())
            if key == "ai provider" and self._provider() in ENGINE_PROVIDERS
            else 0
        )
        anchor = QRect(widget.mapTo(self._win, widget.rect().topLeft()), widget.size())

        popup = Popup(self._win, options, current, anchor)
        self._win._popup = popup

        def picked(index, k=key, opts=tuple(options)):
            value = opts[index]
            self._on_change(k, value)  # 换家的话重排已经在里面做了
            if k != "ai provider":
                widget.setText(str(value))

        popup.picked.connect(picked)

    # ---------------- 探测 ----------------
    def _probe_now(self):
        self._info = self._info or {}
        probe = EngineProbe(self)
        probe.ready.connect(self._on_probe)
        probe.start()
        self._probe = probe

    def _on_probe(self, info):
        self._info = info
        if self._shop is not None:
            if info.get("catalog"):
                self._shop._catalog = [_OLLAMA_LINK] + list(info["catalog"])
            self._shop.set_state(
                installed=info.get("installed") or [],
                usable=info.get("usable", 0.0),
                vram=info.get("vram", 0.0),
            )
        # 模型选择框的文字跟着已装列表走
        if "model" in self._choices:
            options = self._model_options()
            self._cfg["model"] = self._cfg.get("model") or (options[0] if options else "")
            self._choices["model"].setText(str(self._cfg.get("model", "")))
        if self._want_model and self._want_model in (info.get("installed") or []):
            self._cfg["model"] = self._want_model
            self._on_change("model", self._want_model)
            if "model" in self._choices:
                self._choices["model"].setText(self._want_model)
            self._want_model = ""
        self.update()

    # ---------------- 下载 ----------------
    def _shop_pick(self, name):
        installed = set(self._info.get("installed") or [])
        if name in installed:
            self._cfg["model"] = name
            self._on_change("model", name)
            if "model" in self._choices:
                self._choices["model"].setText(name)
            return
        if self._pull is not None and self._pull.isRunning():
            return

        state = load_engine_module("API-Engines/state.py", "state")
        state.clear()
        state.start_pull(name)

        self._want_model = name
        if self._shop is not None:
            self._shop.set_progress(name, 0.0, "准备中…")
        self._pull = EnginePull(name, self)
        self._pull.start()
        self._poll.start()

    def _read_progress(self):
        state = load_engine_module("API-Engines/state.py", "state")
        now = state.get_state()
        if not now.get("model"):
            return
        if self._shop is not None:
            self._shop.set_progress(
                now["model"], now.get("percent", 0.0), now.get("status", ""), now.get("error", ""), now.get("done", False)
            )
        if now.get("done") or now.get("error"):
            self._poll.stop()
            if now.get("done"):
                self._probe_now()  # 装好了重新探一遍，顺便把模型选上
            else:
                self.update()

    # ---------------- 绘制 ----------------
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        self._begin_paint(painter)
        self._paint_title(painter)

        label_font = QFont(TEXT_FAMILY, ROW_LABEL_PT)
        desc_font = QFont(TEXT_FAMILY, ROW_DESC_PT)
        width = self._content_width() - CHOICE_W - 26

        for kind, key, label, desc, top in self._rows:
            painter.setFont(label_font)
            painter.setPen(QColor(ROW_LABEL_COLOR))
            painter.drawText(
                QRectF(PAGE_PAD, top + (10 if desc else (ENGINE_ROW_H - 24) / 2), width, 24),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                label,
            )
            if desc:
                painter.setFont(desc_font)
                painter.setPen(QColor(ROW_DESC_COLOR))
                painter.drawText(
                    QRectF(PAGE_PAD, top + 34, width, 20),
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                    desc,
                )

        if self._is_local() and self._shop is not None:
            # 货架标题 + 一行机器情况，让人知道凭什么叫你下这个
            painter.setFont(QFont(TEXT_FAMILY, 13))
            painter.setPen(QColor(226, 236, 243))
            painter.drawText(
                QRectF(PAGE_PAD, self._shop_top, self._content_width(), 26),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                "模型商店",
            )
            vram = self._info.get("vram", 0.0)
            usable = self._info.get("usable", 0.0)
            if vram:
                hint = f"显存 {vram:.0f}G，留 2G 余量后可用 {usable:.0f}G"
            else:
                hint = "没读到大显存，全部放开，自己掂量"
            if not self._info.get("alive", True):
                hint += " · Ollama 没在跑"
            painter.setFont(QFont(TEXT_FAMILY, 8))
            painter.setPen(QColor(ROW_DESC_COLOR))
            painter.drawText(
                QRectF(PAGE_PAD, self._shop_top + 20, self._content_width(), 18),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                hint,
            )


class SettingsWindow(QWidget):
    def __init__(self):
        super().__init__()
        self._dot = 0.0  # 点的大小 0~1
        self._expand = 0.0  # 扩张进度 0~1
        self._panel_anim = None  # 托住 geometry 动画的引用

        self.setWindowTitle("AuroraEcho 设置")
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        self._screen_rect = QGuiApplication.primaryScreen().geometry()
        self._nav = NavList(self)
        self._nav.hide()
        self._cfg = load_config()
        # 栏目索引 → 页面。没登记的就先留白。
        self._pages = {
            0: SettingsPage(self, "启动", STARTUP_ITEMS, self._cfg, self._apply_setting),
            1: SettingsPage(
                self,
                "动画",
                ANIMATION_ITEMS,
                self._cfg,
                self._apply_setting,
                master_key="animation",
                compact=True,
            ),
            2: EnginePage(self, self._cfg, self._apply_setting, window=self),
            3: SettingsPage(
                self,
                "权限",
                PERMISSION_ITEMS,
                self._cfg,
                self._apply_setting,
                master_key="tools enabled",
                note="以上工具由 AI 自己判断要不要用：如果您的 AI 支持，就可以调用。",
            ),
        }
        for page in self._pages.values():
            page.hide()
        self._popup = None  # 当前打开的下拉，切页/关窗时要收掉
        self._page_index = 0
        self._nav.changed.connect(self._switch_page)
        self._buttons = WindowButtons(self, on_minimize=self._fade_minimize, on_close=self._fade_close)
        self._buttons.hide()
        self._close_anim = None
        self._place_dot()

    def _apply_setting(self, key, value):
        """开关一动就落盘；开机自启顺手同步注册表。"""
        save_config(self._cfg)
        if key == "auto start":
            set_auto_start(value)

    def _switch_page(self, index):
        """切页：旧页往右让开，新页隔一小会儿从下方飘上来，接得上看不断。"""
        self._page_index = index
        try:
            if self._popup is not None:  # 下拉还开着就切页，先收掉，不然它悬在旧页上
                self._popup.close()
        except RuntimeError:
            pass  # 那个下拉已经自己淡完删掉了
        self._popup = None

        for i, page in self._pages.items():
            if i == index:

                def enter(p=page, idx=index):
                    if self._page_index != idx:
                        return
                    p.fade_in()
                    self._stack()  # show() 会把页面顶到最上层，得把按钮再抬回来

                QTimer.singleShot(PAGE_ENTER_GAP, enter)
            else:
                page.fade_out()
        self._stack()  # 抬页面之后必须把按钮抬回来，不然点不到

    def resizeEvent(self, event):
        self._nav.setGeometry(self.rect())
        rect = QRect(PAGE_X, 0, max(0, self.width() - PAGE_X), self.height())
        for page in self._pages.values():
            page.setGeometry(rect)
        self._buttons.move(self.width() - BTN_RIGHT - self._buttons.width(), BTN_TOP)
        super().resizeEvent(event)

    # ---------------- 两个动画属性 ----------------
    @pyqtProperty(float)
    def dotScale(self):
        return self._dot

    @dotScale.setter
    def dotScale(self, value):
        self._dot = value
        self.update()

    @pyqtProperty(float)
    def expand(self):
        return self._expand

    @expand.setter
    def expand(self, value):
        self._expand = value
        self.update()

    # ---------------- 出场编排 ----------------
    def _place_dot(self):
        """先把自己缩成屏幕正中一个小方块，点就画在方块中心。"""
        center = self._screen_rect.center()
        self.setGeometry(
            QRect(
                center.x() - DOT_BOX // 2,
                center.y() - DOT_BOX // 2,
                DOT_BOX,
                DOT_BOX,
            )
        )

    def play_intro(self):
        self.show()
        self.raise_()
        self.activateWindow()

        # 1) 点弹出来
        self._animate(b"dotScale", 1.0, APPEAR_MS, QEasingCurve.Type.OutCubic)
        # 2) 停住，再收回
        QTimer.singleShot(APPEAR_MS + HOLD_MS, self._retract)

    def _retract(self):
        if not self.isVisible():
            return
        self._animate(
            b"dotScale", 0.0, RETRACT_MS, QEasingCurve.Type.InCubic, self._expand_to_full
        )

    def _expand_to_full(self):
        """点收没了，窗口从这个位置长满整块屏幕。"""
        start = self.geometry()
        end = QRect(self._screen_rect)

        def frame(t):
            self.setGeometry(
                QRect(
                    int(start.x() + (end.x() - start.x()) * t),
                    int(start.y() + (end.y() - start.y()) * t),
                    int(start.width() + (end.width() - start.width()) * t),
                    int(start.height() + (end.height() - start.height()) * t),
                )
            )

        self._panel_anim = Motion(
            self, frame, EXPAND_MS, QEasingCurve.Type.OutCubic, self._show_nav
        ).start()

        self._animate(b"expand", 1.0, EXPAND_MS, QEasingCurve.Type.OutCubic)

    def _stack(self):
        """固定叠放顺序：当前内容页垫在下面，窗口按钮永远最上面。

        页面会把内容区整个盖住（连右上角那对按钮的位置也盖），
        所以每次 show/raise 页面之后，都要把按钮再抬回来，否则点击全被页面吃掉。
        """
        page = self._pages.get(self._page_index)
        if page is not None:
            page.raise_()
        self._buttons.raise_()

    def _show_nav(self):
        """铺满之后，条目再逐条滑进来；内容页和按钮稍晚一点淡出来。"""
        self._nav.setGeometry(self.rect())
        self._nav.show()
        self._nav.raise_()
        self._nav.start()

        page = self._pages[self._page_index]
        page.show()
        self._buttons.show()
        self._stack()

        QTimer.singleShot(PAGE_FADE_DELAY, page.fade_in)
        QTimer.singleShot(BTN_FADE_DELAY, self._buttons.fade_in)

    def _fade_close(self):
        """关闭：整窗淡到透明再退，别硬切。"""
        self._fade_then(self.close, CLOSE_FADE_MS)

    def _fade_minimize(self):
        """最小化：一样先淡掉，躺下之后再把自己复位成不透明，唤回来才看得见。"""
        def after():
            self.showMinimized()
            self.setWindowOpacity(1.0)

        self._fade_then(after, MINIMIZE_FADE_MS)

    def _fade_then(self, action, ms):
        start = self.windowOpacity()

        self._close_anim = Motion(
            self,
            lambda v: self.setWindowOpacity(start * (1.0 - v)),
            ms,
            QEasingCurve.Type.InOutSine,  # 两头都软，不会显得"啪"一下没了
            action,
        ).start()

    def changeEvent(self, event):
        """从最小化恢复时兜底拉回不透明，免得回来是一片空白。"""
        if event.type() == QEvent.Type.WindowStateChange and not self.isMinimized():
            self.setWindowOpacity(1.0)
        super().changeEvent(event)

    def _animate(self, prop, end, ms, curve, on_finished=None):
        """把一个 0~1 的进度映射到某个属性上：dotScale、expand 都用它。"""
        name = prop.decode() if isinstance(prop, (bytes, bytearray)) else prop
        start = getattr(self, name)

        anim = Motion(
            self,
            lambda v: setattr(self, name, start + (end - start) * v),
            ms,
            curve,
            on_finished,
        ).start()
        self._dot_anim = anim
        return anim

    # ---------------- 绘制 ----------------
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self._expand <= 0.0:
            self._paint_dot(painter)
        else:
            self._paint_panel(painter)

    def _paint_dot(self, painter):
        scale = self._dot
        if scale <= 0.01:
            return

        center = QPointF(self.rect().center())

        # 最外层柔光：让点看起来是"发光"的，而不是贴上去的色块
        if GLOW_R > 0:
            glow = QRadialGradient(center, GLOW_R * scale)
            glow.setColorAt(0.0, QColor(GREEN.red(), GREEN.green(), GREEN.blue(), 70))
            glow.setColorAt(1.0, QColor(GREEN.red(), GREEN.green(), GREEN.blue(), 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(glow)
            painter.drawEllipse(center, GLOW_R * scale, GLOW_R * scale)

        # 半透明光环
        ring_color = QColor(GREEN)
        ring_color.setAlpha(96)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(ring_color, RING_WIDTH))
        radius = RING_R * scale
        painter.drawEllipse(center, radius, radius)

        # 中间实心核，全不透明
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(GREEN)
        core = CORE_R * scale
        painter.drawEllipse(center, core, core)

    def _paint_panel(self, painter):
        rect = QRectF(self.rect())
        radius = CORNER * (1.0 - self._expand)

        path = QPainterPath()
        path.addRoundedRect(rect, radius, radius)

        gradient = QLinearGradient(0.0, 0.0, 0.0, rect.height())
        gradient.setColorAt(0.0, BG_TOP)
        gradient.setColorAt(1.0, BG_BOTTOM)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(gradient)
        painter.drawPath(path)

        # 极光绿描边，扩张过程里逐渐淡掉，铺满屏后就看不见了
        alpha = int(70 * (1.0 - self._expand))
        if alpha > 0:
            border = QColor(GREEN)
            border.setAlpha(alpha)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(border, 1.2))
            painter.drawPath(path)


def main():
    app = QApplication(sys.argv)
    window = SettingsWindow()
    window.play_intro()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
"""AuroraEcho 设置窗口。

目前只有出场动效，控件之后再加：
  中心一颗绿点（实心核 + 半透明光环）→ 停 0.5s → 收回 → 扩张成全屏。

窗口是无边框 + 透明底，所有像素都自己画，所以扩张过程中不会有系统边框闪出来。
"""

import importlib.util
import json
import math
import re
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
    QKeySequence,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PyQt6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QGraphicsOpacityEffect,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QWidget,
)

# ---------------- 可调常量：全部来自 config/params.json 的 Settings 节 ----------------
import sys as _sys
_sys.path.insert(0, str(Path(__file__).resolve().parent))  # 从别处启动也能找到 conf.py
import conf as _conf
# ---- 以下是 config/params.json 的默认值；conf.apply 会用那里的真实内容覆盖
# 只给静态检查和「配置丢了」兜底，改数值请改 config/params.json。
ADV_ROW_H = 66
ANIM_HZ = 180
ANIM_TICK_MS = 5
APPEAR_MS = 210
BG_BOTTOM = QColor('#090B0E')
BG_TOP = QColor('#12151A')
BTN_COLOR = QColor('#E4ECF2')
BTN_FADE_DELAY = 380
BTN_FADE_MS = 320
BTN_GAP = 8
BTN_H = 27
BTN_RADIUS = 9.0
BTN_RIGHT = 26
BTN_TOP = 18
BTN_W = 34
CHOICE_W = 240
CLOSE_FADE_MS = 320
CONTENT_W = 620
CORE_R = 9.0
CORNER = 26.0
DOT_BOX = 100
ENGINE_ROW_H = 58
EXPAND_MS = 600
FONT_PT_MAX = 28
FONT_PT_MIN = 8
FONT_ROW_H = 62
FIELD_W = 260
GLOW_R = 45.0
GREEN = QColor('#4AE38A')
HL_BAR = QColor(238, 247, 252, 210)
HL_BG = QColor(255, 255, 255, 22)
HL_BORDER = QColor(255, 255, 255, 34)
HL_MOVE_MS = 500
HOLD_MS = 575
HOTKEY_H = 30
HOTKEY_W = 190
KNOB_COLOR = QColor('#F8FAFC')
LANG_ROW_H = 62
LOG_FAMILY = 'Consolas'
MINIMIZE_FADE_MS = 280
NAV_DUR_MS = 420
NAV_ITEM_GAP = 6
NAV_ITEM_H = 46
NAV_LEFT = 96
NAV_SLIDE = 40
NAV_STAGGER_MS = 55
NAV_WIDTH = 300
PAGE_DEPTH = 1.0
PAGE_ENTER_GAP = 150
PAGE_FADE_DELAY = 240
PAGE_FADE_MS = 320
PAGE_FADE_OUT_MS = 220
PAGE_IN_MS = 350
PAGE_OUT_MS = 200
PAGE_OUT_X = 36.0
PAGE_PAD = 66
PAGE_RISE = 18.0
PAGE_TICK_MS = 8
PAGE_TITLE_PT = 18
PARAM_ROW_H = 26
RETRACT_MS = 255
RING_R = 21.0
RING_WIDTH = 3.75
ROW_COMPACT_H = 56
ROW_DESC_COLOR = QColor('#7E8B99')
ROW_DESC_PT = 9
ROW_H = 66
ROW_LABEL_COLOR = QColor('#DEE8F0')
ROW_LABEL_PT = 13
RUN_KEY = 'Software\\Microsoft\\Windows\\CurrentVersion\\Run'
RUN_NAME = 'AuroraEcho'
SHOP_HEAD_GAP = 46  # 标题和副标题两行都在这段里，货架框别顶上来
SHOP_ROW_H = 44
SHOP_VIEW_ROWS = 8  # 货架一屏露几行，其余滚：Ultra 的清单长，不滚会顶出屏幕
STEP_H = 30
STEP_W = 120
TEXT_COLOR = QColor('#C9D3DD')
TEXT_FAMILY = 'Microsoft YaHei UI'
TEXT_PT = 15
TEXT_SELECTED = QColor('#F6FAFD')
THEME_CARD_H = 84
THEME_GAP = 12
THEME_PATH_H = 34
THEME_PATH_TOP_GAP = 18
THEME_PREVIEW = 56
TITLE_COLOR = QColor('#E8F0F6')
TITLE_FAMILIES = ['Bahnschrift SemiBold', 'Bahnschrift', 'Cascadia Mono', 'Consolas']
TITLE_GAP = 26
TITLE_HEIGHT = 34
TITLE_PT = 21
TITLE_SPACING = 3.2
TITLE_TEXT = 'Aurora Echo'
TITLE_TOP = 92
TOGGLE_H = 28
TOGGLE_KNOB = 22
TOGGLE_MS = 180
TOGGLE_PAD = 3
TOGGLE_W = 48
TRACK_OFF = QColor(255, 255, 255, 26)
TRACK_ON = QColor(74, 227, 138, 235)
TTS_ROW_H = 62
WAKE_CARD_H = 152
WAKE_DEFAULT = '你好极光'
WAKE_ROW_H = 62
WAKE_WORD_W = 220
# ---- Ultra：窗口背景 ----
BG_CARD_GAP = 10
BG_CARD_H = 64
BG_SWATCH = 26
BG_SWATCH_GAP = 10
BACKDROP_MODES = ('渐变', '纯色', '图片', '透明', '毛玻璃')
BACKDROP_COLORS = (
    '#0A0F1E',  # 深夜蓝
    '#0B1A16',  # 墨绿
    '#141024',  # 紫黑
    '#1B1420',  # 酒红
    '#0D1B24',  # 深青
    '#221610',  # 暖棕
    '#101418',  # 石墨
    '#000000',  # 纯黑
)

_conf.apply(globals(), "Settings")



# ---------------- 条目列表 ----------------
# 左侧导航在 config/options.json 的 nav 里
NAV_ITEMS = list(_conf.options("nav"))


# 日志行：[21:22:41] [Load/ING] 正在加载模型（老日志带毫秒、带圆括号也认）
NEW_LINE = re.compile(r"^\[(\d{2}:\d{2}:\d{2})(?:[:.]\d{3})?\]\s*\[([^\[\]]+)\]\s*(.*)$")

# 选中的底色改成浅白，绿色只留在极光本身，不然整块看着发绿、发"僵尸"

# 左上角标题

# 右上角窗口按钮：只有最小化和关闭


# ---------------- 启动页 ----------------
PAGE_X = NAV_LEFT + NAV_WIDTH + 24  # 内容区左边界（窗口坐标）
ROW_TOP = TITLE_TOP + 64  # 第一行的 y
# 整段切页 = PAGE_ENTER_GAP + PAGE_IN_MS = 0.5 秒，两头交叠 50ms，不叠字


# 开关

# ---------------- 配置 ----------------
CONFIG_PATH = (
    Path(__file__).resolve().with_name("config") / "startup" / "AuroraEcho.json"
)
# 唤醒词单独一个文件，听写那边（listen.py）就认这个路径
WAKE_FILE = Path(__file__).resolve().with_name("config") / "ListenKeyWords.json"

# 用户设置的默认值：整张表在 config/settings.defaults.json
DEFAULT_CONFIG = _conf.defaults()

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
    ("animate input", "输入框渐变动画", "窗口底下那个打字框滑出来的那一下；关掉就直接摆在那儿"),
    ("auto hide after answer", "答完自动收起窗口", "回答显示完就淡回托盘；鼠标停在窗口上或正在打字就先不收"),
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
    ("perm screen", "截屏", "把当前屏幕拍成图片存到 assets/screenshots/；配了看图的模型会直接看到画面"),
    ("perm write file", "操控本地文件", "写、改、删、移动文件；开了等于把文件系统交给它"),
    ("perm system", "操控系统", "执行命令、看进程；开了等于把整台机器交出去"),
)

# 高级操作页：前三行是开关，第四行是录快捷键，下面全是常量
ADV_ITEMS = (
    ("surface control", "启用表面化操控", "让 AI 真的按键、点鼠标、调音量、锁屏；底层走 System32"),
    ("custom tts", "自行设置 TTS 语音", "不用系统朗读，改走自己的语音合成（在 API-Engines 里配）"),
    ("lock screen", "支持在锁屏界面调用", "锁屏时也能唤起 AuroraEcho 回答问题"),
    ("debug log", "调试日志", "把每一行运行输出带时间戳写进 logs/；排查完请关掉，平时只打在控制台"),
)

# 高级页下半截：日志语言 + 朗读引擎 / 音色，三个下拉，跟上面的开关同一套行距
LOG_ITEMS = (
    ("log language", "日志语言", "日志里那半句写中文还是英文；类型和斜杠不跟着变"),
)
TTS_ITEMS = (
    ("tts engine", "朗读引擎", "回答念出来用哪套嗓子；Edge 最自然，但要联网"),
    ("tts voice", "朗读音色", "Edge 走在线音色，系统走本机装好的语音"),
)
# 三行下拉按这个顺序从上往下排：先语言，再嗓子
CHOICE_ITEMS = LOG_ITEMS + TTS_ITEMS

# 唤出页：五条配置 + 顶上那块方案说明
WAKE_ITEMS = (
    ("wake popup", "唤出时弹出窗口", "关掉就只在托盘里亮一下，不抢焦点"),
    ("voice only", "问答时不显示窗口", "响一声就把答案念出来，界面全程不弹；默认关"),
    ("wake sound", "播放音效", "总开关；音效文件在 assets/sound/，唤醒一声、答完一声"),
    ("wake chime", "唤醒时提示音", "听到唤醒词的那一刻响一下，确认它听见了"),
    ("wake icon", "接受指令之后显示图标", "答完不立刻消失，留个小图标等你下一句"),
)

# 外观页：四张主题卡片，每张左边画一个小样，右边名字 + 一句说明
# 主题清单在 config/options.json 的 themes 里
THEMES = tuple((a, b) for a, b in _conf.options("themes"))


_BASE = None  # 打开设置窗时读到的那份配置，保存时拿它判断"哪些键真的被改过"


def load_config():
    """读配置，缺键补默认，坏值丢掉——不认识的自定义键原样留着。"""
    global _BASE
    print("[CONFIG] 读取配置")
    cfg = dict(DEFAULT_CONFIG)
    try:
        raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError:
        _BASE = dict(cfg)
        return cfg
    except Exception as exc:
        print("[配置] 解析失败，用默认值：", exc)
        _BASE = dict(cfg)
        return cfg

    if not isinstance(raw, dict):
        _BASE = dict(cfg)
        return cfg

    for key, value in raw.items():
        default = DEFAULT_CONFIG.get(key)
        if isinstance(default, bool) and not isinstance(value, bool):
            print(f"[配置] {key} 需要 true/false，忽略 {value!r}")
            continue
        cfg[key] = value
    _BASE = dict(cfg)
    return cfg


def save_config(cfg):
    """先写临时文件再替换，避免写到一半断电留个半截 JSON。

    写之前先跟磁盘上那份合并，只落"这次真的改过"的键。
    设置窗一开就是好几分钟，这期间主程序或另一个设置窗可能改过配置；
    拿上一整份旧快照盖回去，等于把别人刚打开的功能又关掉——
    "自动朗读明明开了却不念"就是这么来的。
    """
    print("[CONFIG] 写配置")
    if _BASE is not None:
        try:
            fresh = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            if isinstance(fresh, dict):
                merged = dict(fresh)
                for key, value in cfg.items():
                    if _BASE.get(key) != value:
                        merged[key] = value  # 本次改过的才盖上去
                cfg = merged
        except FileNotFoundError:
            pass
        except Exception as exc:
            print("[CONFIG] merge skipped:", exc)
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


def load_wake_word():
    """唤醒词存在 config/ListenKeyWords.json，和听写模块共用一份。"""
    print("[WAKE] 读唤醒词")
    try:
        text = json.loads(WAKE_FILE.read_text(encoding="utf-8")).get("key", "")
        text = (text or "").replace(" ", "").strip()
        return text or WAKE_DEFAULT
    except Exception:
        return WAKE_DEFAULT


def clean_wake_word(text):
    """只留字：空格、标点、换行都不算，太短就退回默认。"""
    print(f"[WAKE] 清洗唤醒词 {text[:20]!r}")
    keep = "".join(ch for ch in str(text) if not ch.isspace() and ch not in "，。、！？,.'\"")
    return keep if len(keep) >= 2 else WAKE_DEFAULT


def save_wake_word(text):
    """写回 ListenKeyWords.json，同时把副本记进主配置，方便别处引用。"""
    print(f"[WAKE] 保存唤醒词 {text[:20]!r}")
    word = clean_wake_word(text)
    try:
        WAKE_FILE.parent.mkdir(parents=True, exist_ok=True)
        temp = WAKE_FILE.with_name(WAKE_FILE.name + ".tmp")
        temp.write_text(json.dumps({"key": word}, ensure_ascii=False, indent=4), encoding="utf-8")
        temp.replace(WAKE_FILE)
        print("[唤出] 唤醒词已改为", word)
    except Exception as exc:
        print("[唤出] 唤醒词保存失败：", exc)
    return word


def self_command():
    """开机自启要执行的那个"自己"。

    打包成 exe 之后就是 exe 本身；现在还是脚本，就直接指向 AuroraEcho.py，
    交给系统的 .py 关联去起，不再绕 pythonw.exe。
    """
    print("[STARTUP] 拼自启命令")
    if getattr(sys, "frozen", False):
        return f'"{Path(sys.executable)}"'
    return f'"{Path(__file__).resolve().with_name("AuroraEcho.py")}"'


def set_auto_start(enabled):
    """开机自启：往 HKCU 的 Run 项里写一条命令，不需要管理员。"""
    print(f"[STARTUP] 开机自启 {'打开' if enabled else '关掉'}")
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


class Motion(QObject):
    """高帧率动画：定时器只负责喊"该算一帧了"，进度由真实时间决定。

    和 QPropertyAnimation 的区别：
      1. 每 5ms 一跳（约 200Hz 采样），曲线细到看不出台阶；
      2. 进度 = 已经过去的时间 / 总时长，机器卡一下也只是少画几帧，不会把动画拖长；
      3. on_frame 收到的已经是缓动后的值，调用方拿到就用。
    """

    def __init__(
        self,
        parent,
        on_frame,
        duration,
        curve=QEasingCurve.Type.Linear,
        on_done=None,
        tick_ms=None,
    ):
        super().__init__(parent)
        self._on_frame = on_frame
        self._on_done = on_done
        self._duration = max(1, int(duration))
        self._curve = curve if isinstance(curve, QEasingCurve) else QEasingCurve(curve)
        self._clock = QElapsedTimer()
        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        # 默认 5ms（≈200Hz）；整页淡入这种每帧都要重画一遍的，传大一点省机器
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
        print("[ANIM] 条目开始滑入")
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
        print(f"[UI] 选中栏目 {index}")
        if index == self._current:
            return
        self._current = index
        start_y = self._hl_y
        end_y = float(self._row_top(index))
        self._hl_anim = Motion(
            self,
            lambda v: setattr(self, "hlY", start_y + (end_y - start_y) * v),
            HL_MOVE_MS,
            QEasingCurve.Type.InOutSine,  # 1.5 秒里两头缓、中间匀，滑过去才有"推"的质感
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
                T(name),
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
        print(f"[UI] 开关拨到 {checked}")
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
        """进场：极轻地往上飘一点，主要是显出来。

        整段 0.35 秒，曲线用 InOutSine——两头都不撞墙，短时长也不显急。
        位移只留 18px：位置动画是一格一格走的，走得越少越看不出来，
        真正的细全靠透明度（它是连续量，没有台阶）。
        """
        print(f"[ANIM] 页面进场 {self._title}")
        self._stop_anim()
        self.show()
        self._set_motion(shift_x=0.0, rise=PAGE_RISE, depth=1.0)
        self.fade = 0.0
        self._anim = Motion(
            self,
            self._apply_in,
            PAGE_IN_MS,
            QEasingCurve.Type.InOutSine,
            tick_ms=PAGE_TICK_MS,
        ).start()

    def _apply_in(self, t):
        """t 0→1：整段匀速变实，落定时正好满，中间没有半截停顿。"""
        self._set_motion(rise=PAGE_RISE * (1.0 - t))
        self.fade = t

    def fade_out(self):
        """退场：轻轻往右让一点、慢慢淡下去，和新页的浮现完全同步。"""
        print(f"[ANIM] 页面退场 {self._title}")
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
            self.fade = alpha0 * (1.0 - t) ** 1.1

        self._anim = Motion(
            self,
            frame,
            PAGE_OUT_MS,
            QEasingCurve.Type.InOutSine,
            self._hide_if_faded,
            tick_ms=PAGE_TICK_MS,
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
            T(self._title),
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
        self._compact = compact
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
        if self._compact:
            self._row_h = self._fit_row_h()
        for i, (key, _, _) in enumerate(self._items):
            x = PAGE_PAD + width - TOGGLE_W
            y = ROW_TOP + i * self._row_h + (self._row_h - TOGGLE_H) // 2
            self._movers[key] = (self._toggles[key], x, y, TOGGLE_W, TOGGLE_H)
        super()._relayout()

    def _fit_row_h(self):
        """紧凑页按页面高度反算行高。

        动画页条目最多（18 条），屏幕矮一点、缩放开大一点，最后几行就出屏了。
        宁可每行挤两像素，也不能让用户看不到最下面那几项。
        """
        count = max(1, len(self._items))
        avail = self.height() - ROW_TOP - 24
        if avail <= 0:
            return ROW_COMPACT_H  # 还没定尺寸，先按标准排
        return max(44.0, min(float(ROW_COMPACT_H), avail / count))

    def _refresh_enabled(self):
        """总开关关掉：下面所有行直接灰掉，连点都点不动。"""
        master_on = True
        if self._master is not None:
            master_on = bool(self._cfg.get(self._master, True))
        for key, toggle in self._toggles.items():
            toggle.setEnabled(True if key == self._master else master_on)
        self.update()

    def _on_toggle(self, key, value):
        print(f"[SETTINGS] 开关 {key} = {value}")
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
                T(name),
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
                    T(desc),
                )

        if self._note:
            # 落在最后一行底下，淡一点，只当提示不当正文
            painter.setFont(QFont(TEXT_FAMILY, 9))
            painter.setPen(QColor(126, 139, 153, 150))
            painter.drawText(
                QRectF(PAGE_PAD, ROW_TOP + len(self._items) * self._row_h + 6, width + 24, 22),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                T(self._note),
            )


# ---------------- AI 引擎页 ----------------
# AI 引擎清单在 config/options.json 的 providers 里
ENGINE_PROVIDERS = tuple(_conf.options("providers"))

# 推理深度六档：存的是短名，下拉里给人看的是带解释的长句
# 推理深度六档：档位和说明都在 config/options.json
THINK_LEVELS = tuple(_conf.options("think_levels"))
THINK_LABELS = tuple(_conf.options("think_labels"))
ENGINE_ROOT = Path(__file__).resolve().parent  # 仓库根
ENGINES_DIR = ENGINE_ROOT / "API-Engines"

# 探测还没回来时先拿这份垫着，摸到真实清单后会被覆盖
_FALLBACK_CATALOG = (
    ("deepseek-r1:1.5b", 1.1, "应急用，显存再紧也能塞"),
    ("qwen3:1.7b", 1.4, "最小的 Qwen3，会思考"),
    ("llama3.2:3b", 2.0, "最小，跑得飞快"),
    ("qwen3:4b", 2.6, "新一点的 4B，会思考"),
    ("phi4-mini", 2.5, "微软小模型，英文顺"),
    ("qwen2.5vl:3b", 3.2, "能看图：截图问答靠它"),
    ("gemma3:4b", 3.3, "谷歌系，文风克制"),
    ("qwen2.5:4b", 2.6, "轻快，日常够用"),
    ("qwen2.5:7b", 4.7, "综合最稳的 7B"),
    ("qwen2.5-coder:7b", 4.7, "写代码专用"),
    ("llava:7b", 4.7, "老牌视觉模型"),
    ("llama3.1:8b", 4.9, "最通用的一代"),
    ("qwen3:8b", 5.2, "默认，思考型"),
    ("deepseek-r1:8b", 5.2, "推理见长的 8B"),
    ("yi:9b", 5.4, "零一万物，中文强"),
    ("glm4:9b", 5.5, "智谱系，中文顺"),
    ("minicpm-v", 5.5, "端侧视觉，中文截图 OCR 强"),
    ("gemma2:9b", 5.8, "谷歌 9B"),
    ("qwen2.5vl:7b", 6.0, "视觉 7B，看截图最准"),
    ("qwen3:14b", 9.3, "14B，8G 显存会爆，质量上一档"),
    ("deepseek-r1:14b", 9.0, "推理 14B，显存大再上"),
    ("qwen2.5:14b", 9.0, "综合 14B"),
    ("mistral:7b", 4.1, "老牌快枪手"),
    ("qwen2.5-coder:1.5b", 1.0, "代码提示，小到哪都能塞"),
    ("nomic-embed-text", 0.3, "向量模型，给知识库用"),
    ("llama3.1:70b", 40.0, "70B，得 48G 显存才跑得动"),
)

# 货架第一行：不是模型，体积写 -1 表示"点了开官网"
_OLLAMA_LINK = ("Ollama 下载链接", -1.0, "还没装就先装它，装完回来自动连")


def load_engine_module(rel_path, name):
    """按路径装模块：文件名带减号，import 语句装不了，只能这么拿。

    装过的留在 sys.modules 里，第二次直接取，避免重复执行顶层的活。
    """
    print(f"[MODULE] 装载 {name}")
    if name in sys.modules:
        return sys.modules[name]
    path = ENGINE_ROOT / rel_path
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


# 来不及跑完、又不该被销毁的线程先寄在这儿：引用留着，它们自己跑完再被回收
_PARKED = []


_I18N = None


def i18n_module():
    """语言包模块：界面文案和日志文案共用一份，翻译表在 assets/languages/。"""
    global _I18N
    if _I18N is not None:
        return _I18N
    try:
        _I18N = load_engine_module("API-Engines/i18n.py", "ae_i18n")
    except Exception as exc:
        print("[语言] 装不上语言模块：", exc)
    return _I18N


def T(text):
    """界面文案过一遍翻译：中文模式原样返回，英文模式查表。

    页面上的字都是在 paintEvent 里现画的，所以语言一换，重画一遍就全变了，
    不用把整个窗口重建。
    """
    mod = i18n_module()
    return mod.ui(text) if mod is not None else text


def logbook_module():
    """日志模块：设置窗自己也用同一份，开关一动就能就地生效。"""
    print("[LOG] 装载日志模块")
    try:
        return load_engine_module("API-Engines/logbook.py", "ae_logbook")
    except Exception as exc:
        print("[日志] 装不上日志模块：", exc)
        return None


def tts_module():
    """朗读模块：下拉的选项、本机有哪些语音，都从它这儿问。"""
    print("[TTS] 装载朗读模块")
    try:
        return load_engine_module("API-Engines/voice/tts.py", "ae_tts")
    except Exception as exc:
        print("[朗读] 装不上 tts 模块：", exc)
        return None


def park_thread(thread, wait_ms=1500):
    """别让还在跑的 QThread 跟着窗口一起被销毁——"QThread: Destroyed while
    thread is still running" 这句警告就是这么来的。

    先给一点时间让它自己收尾；还不完就摘掉父对象、留个引用，
    让它在后台跑完，而不是在窗口析构时被硬砍。
    """
    print("[THREAD] 线程先寄住，让它自己跑完")
    if thread is None:
        return
    try:
        if not thread.isRunning():
            return
        thread.wait(wait_ms)
        if thread.isRunning():
            thread.setParent(None)
            _PARKED.append(thread)
    except RuntimeError:
        pass  # 底层对象已经被 Qt 删掉了，没什么可等的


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
        print(f"[UI] 点开选择框 {self._text}")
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


class Stepper(QWidget):
    """字号那种一档一档的数值：[−] 12 pt [+]，点一下改一档，滚轮也能滚。"""

    changed = pyqtSignal(int)

    def __init__(self, value, low, high, parent=None, suffix="pt"):
        super().__init__(parent)
        self._value = int(value)
        self._low = int(low)
        self._high = int(high)
        self._suffix = suffix
        self._hover = 0  # 0 = 没悬停，-1 = 减号，1 = 加号
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def value(self):
        return self._value

    def setValue(self, value, notify=False):
        value = max(self._low, min(self._high, int(value)))
        if value == self._value:
            return
        self._value = value
        self.update()
        if notify:
            self.changed.emit(value)

    def _part_at(self, pos):
        """点的是左半边（减）还是右半边（加）。"""
        return -1 if pos.x() < self.width() / 2 else 1

    def _step(self, part):
        self.setValue(self._value + part, notify=True)
        print(f"[UI] 步进：{self._value}{self._suffix}")

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._step(self._part_at(event.position()))
        super().mousePressEvent(event)

    def wheelEvent(self, event):
        self._step(1 if event.angleDelta().y() > 0 else -1)
        event.accept()

    def mouseMoveEvent(self, event):
        part = self._part_at(event.position())
        if part != self._hover:
            self._hover = part
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        if self._hover:
            self._hover = 0
            self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(0.5, 1, self.width() - 1, self.height() - 2)
        painter.setPen(QPen(QColor(255, 255, 255, 40), 1))
        painter.setBrush(QColor(255, 255, 255, 10))
        painter.drawRoundedRect(rect, 8, 8)

        # 中缝一条淡线，把减和加分开
        mid_x = rect.center().x()
        painter.setPen(QPen(QColor(255, 255, 255, 22), 1))
        painter.drawLine(QPointF(mid_x, rect.top() + 6), QPointF(mid_x, rect.bottom() - 6))

        cy = rect.center().y()
        accent = QColor(124, 247, 208, 235)
        dim = QColor(200, 212, 222, 220)
        painter.setPen(QPen(accent if self._hover < 0 else dim, 1.6))
        painter.drawLine(QPointF(rect.left() + 13, cy), QPointF(rect.left() + 23, cy))
        painter.setPen(QPen(accent if self._hover > 0 else dim, 1.6))
        painter.drawLine(QPointF(rect.right() - 23, cy), QPointF(rect.right() - 13, cy))
        painter.drawLine(QPointF(rect.right() - 18, cy - 5), QPointF(rect.right() - 18, cy + 5))

        painter.setFont(QFont(TEXT_FAMILY, 10))
        painter.setPen(QColor(232, 240, 246))
        painter.drawText(
            QRectF(rect.left() + 26, rect.top(), rect.width() - 52, rect.height()),
            Qt.AlignmentFlag.AlignCenter,
            f"{self._value} {self._suffix}",
        )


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
        print("[UI] 关闭下拉")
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
            # Ultra 不做"装不下就不给装"：显存不够也让它下，标个偏大提醒一句
            return "偏大 · 可下"
        return "下载"

    def _index_at(self, pos):
        index = int(pos.y() // SHOP_ROW_H)
        return index if 0 <= index < len(self._catalog) else -1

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
        if index >= 0 and event.button() == Qt.MouseButton.LeftButton:
            name, size, _ = self._catalog[index]
            if size < 0:
                QDesktopServices.openUrl(QUrl("https://ollama.com/download"))
            else:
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
            usable = state != "偏大 · 可下"
            busy = self._pulling == name

            if i == self._hover and usable:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(255, 255, 255, 16))
                painter.drawRoundedRect(row, 9, 9)

            name_color = QColor(232, 240, 246) if usable else QColor(232, 240, 246, 150)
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
                    "偏大 · 可下": QColor(240, 179, 107, 190),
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
        print("[AI] 探测本机模型")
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
        print("[MODEL] 开始下载模型")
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
        self._shop_scroll = None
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
                ("choice", "thinking level", "推理深度", "极低=完全不思考直接答；极高=深度推理加自检会慢些；情感=先共情再开口"),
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
        self._shop_scroll = None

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
            # Ultra 的货架有二十五六个模型，一屏放不下：外面套一层滚动，
            # 只露 SHOP_VIEW_ROWS 行，滚轮往下翻。滚动条压成一根细亮线。
            self._shop_scroll = QScrollArea(self)
            self._shop_scroll.setWidget(self._shop)
            self._shop_scroll.setWidgetResizable(False)
            self._shop_scroll.setFrameShape(QFrame.Shape.NoFrame)
            self._shop_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self._shop_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
            self._shop_scroll.setStyleSheet(
                "QScrollArea{background:transparent;border:none;}"
                "QScrollBar:vertical{background:transparent;width:8px;margin:2px 0;}"
                "QScrollBar::handle:vertical{background:rgba(255,255,255,60);border-radius:4px;min-height:24px;}"
                "QScrollBar::handle:vertical:hover{background:rgba(124,247,208,150);}"
                "QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{height:0;}"
                "QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical{background:transparent;}"
            )
            self._movers["shop"] = (
                self._shop_scroll,
                0,
                self._shop_top + SHOP_HEAD_GAP,
                0,
                SHOP_ROW_H * SHOP_VIEW_ROWS,
            )
            self._shop.set_state(
                installed=self._info.get("installed") or [],
                usable=self._info.get("usable", 0.0),
                vram=self._info.get("vram", 0.0),
            )
        else:
            self._shop_top = 0
            self._shop_scroll = None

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
        self._size_shop()

    def _size_shop(self):
        """货架本体跟着内容宽度走，高度按行数算；滚不滚由外面那层滚动窗口决定。"""
        if self._shop is None:
            return
        inner = max(120, self._content_width() - 10)
        self._shop.setFixedSize(inner, SHOP_ROW_H * len(self._shop._catalog) + 20)

    # ---------------- 写入 ----------------
    def _apply_change(self, key, value):
        """所有改动都走这里：先落盘，换服务商就整页重排。"""
        print(f"[SETTINGS] 引擎设置 {key} = {value!r}")
        self._cfg[key] = value
        self._save_cb(key, value)
        if key == "ai provider":
            self._build()

    def _save_field(self, key, text):
        print(f"[SETTINGS] 填写 {key} = {text!r}")
        self._cfg[key] = text.strip()
        self._on_change(key, self._cfg[key])

    def _save_toggle(self, key, value):
        self._cfg[key] = value
        self._on_change(key, value)

    # ---------------- 下拉 ----------------
    def _open_choice(self, key):
        print(f"[UI] 打开下拉 {key}")
        widget = self._choices.get(key)
        if widget is None or self._win is None:
            return
        if key == "ai provider":
            options, values = list(ENGINE_PROVIDERS), list(ENGINE_PROVIDERS)
            now = self._provider()
        elif key == "thinking level":
            # 下拉显示长解释，落盘只存短名
            options, values = list(THINK_LABELS), list(THINK_LEVELS)
            now = self._cfg.get("thinking level", "普通")
        else:
            options, values = self._model_options(), self._model_options()
            now = self._cfg.get("model", "")
        if not options:
            return
        current = values.index(now) if now in values else 0
        anchor = QRect(widget.mapTo(self._win, widget.rect().topLeft()), widget.size())

        popup = Popup(self._win, options, current, anchor)
        self._win._popup = popup

        def picked(index, k=key, vals=tuple(values)):
            value = vals[index]
            self._on_change(k, value)  # 换家的话重排已经在里面做了
            if k != "ai provider":
                widget.setText(str(value))

        popup.picked.connect(picked)

    # ---------------- 收尾 ----------------
    def shutdown(self):
        """关窗前的收尾：探测和下载都是后台线程，走之前得安顿好。

        下载线程尤其不能等——一个 5GB 模型能拉十分钟，等不起，
        所以 park_thread 只在很短时间里等一下，没完就摘掉父对象让它继续跑。
        """
        print("[THREAD] 引擎页收尾")
        park_thread(getattr(self, "_probe", None))
        park_thread(getattr(self, "_pull", None))

    # ---------------- 探测 ----------------
    def _probe_now(self):
        print("[AI] 探测 Ollama")
        self._info = self._info or {}
        probe = EngineProbe(self)
        probe.ready.connect(self._on_probe)
        probe.start()
        self._probe = probe

    def _on_probe(self, info):
        print("[AI] 探测结果回来")
        self._info = info
        if self._shop is not None:
            if info.get("catalog"):
                self._shop._catalog = [_OLLAMA_LINK] + list(info["catalog"])
            self._shop.set_state(
                installed=info.get("installed") or [],
                usable=info.get("usable", 0.0),
                vram=info.get("vram", 0.0),
            )
            self._size_shop()  # 清单变长了，滚动区里的高度跟着重算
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
        print(f"[MODEL] 选中模型 {name}")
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
                T(label),
            )
            if desc:
                painter.setFont(desc_font)
                painter.setPen(QColor(ROW_DESC_COLOR))
                painter.drawText(
                    QRectF(PAGE_PAD, top + 34, width, 20),
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                    T(desc),
                )

        if self._is_local() and self._shop is not None:
            # 货架标题 + 一行机器情况，让人知道凭什么叫你下这个
            painter.setFont(QFont(TEXT_FAMILY, 13))
            painter.setPen(QColor(226, 236, 243))
            painter.drawText(
                QRectF(PAGE_PAD, self._shop_top, self._content_width(), 26),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                T("模型商店"),
            )
            vram = self._info.get("vram", 0.0)
            usable = self._info.get("usable", 0.0)
            if vram:
                hint = T("显存 {}G，留 2G 余量后可用 {}G").format(vram, usable)
            else:
                hint = T("没读到大显存，全部放开，自己掂量")
            if not self._info.get("alive", True):
                hint += " · Ollama 没在跑"
            painter.setFont(QFont(TEXT_FAMILY, 8))
            painter.setPen(QColor(ROW_DESC_COLOR))
            painter.drawText(
                QRectF(PAGE_PAD, self._shop_top + 20, self._content_width(), 18),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                hint,
            )


class HotkeyField(QWidget):
    """点一下进入录制，按下组合键就记住；Esc 只取消这一次录制，不关窗口。"""

    changed = pyqtSignal(str)

    def __init__(self, parent, value=""):
        super().__init__(parent)
        self._value = value or ""
        self._capturing = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def value(self):
        return self._value

    def setValue(self, text):
        self._value = text or ""
        self.update()

    def mousePressEvent(self, event):
        print("[KEY] 开始录制快捷键")
        if event.button() == Qt.MouseButton.LeftButton:
            self._capturing = True
            self.setFocus()
            self.update()
        super().mousePressEvent(event)

    def focusOutEvent(self, event):
        if self._capturing:
            self._capturing = False
            self.update()
        super().focusOutEvent(event)

    def keyPressEvent(self, event):
        print("[KEY] 录到一个键")
        if not self._capturing:
            return super().keyPressEvent(event)

        if event.key() == Qt.Key.Key_Escape:
            self._capturing = False
            self.update()
            return

        mods = event.modifiers()
        only_modifier = event.key() in (
            Qt.Key.Key_Control,
            Qt.Key.Key_Shift,
            Qt.Key.Key_Alt,
            Qt.Key.Key_Meta,
        )
        if only_modifier:
            return  # 只按住修饰键，还没按到真正的键，继续等

        parts = []
        if mods & Qt.KeyboardModifier.ControlModifier:
            parts.append("Ctrl")
        if mods & Qt.KeyboardModifier.AltModifier:
            parts.append("Alt")
        if mods & Qt.KeyboardModifier.ShiftModifier:
            parts.append("Shift")
        if mods & Qt.KeyboardModifier.MetaModifier:
            parts.append("Win")
        parts.append(QKeySequence(event.key()).toString())

        text = "+".join(p for p in parts if p)
        if text:
            self._value = text
            self._capturing = False
            self.update()
            self.changed.emit(text)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        painter.setPen(QPen(QColor(255, 255, 255, 34), 1))
        painter.setBrush(QColor(255, 255, 255, 10 if self.underMouse() else 6))
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 8, 8)

        if self._capturing:
            text, color = "按下组合键…", QColor(124, 247, 208, 230)
        elif self._value:
            text, color = self._value, QColor(232, 240, 246)
        else:
            text, color = "点这里绑定", QColor(126, 139, 153, 200)

        painter.setPen(color)
        painter.setFont(QFont(TEXT_FAMILY, 10))
        painter.drawText(
            QRectF(self.rect()),
            Qt.AlignmentFlag.AlignCenter,
            text,
        )


class ParamList(QWidget):
    """常量清单：滚轮翻页，点数值就地改，改完写进配置的覆盖表。

    这堆东西一屏放不下（八十多条），所以自己不画滚动条以外的东西：
    只按当前偏移挑出看得见的那几行来画，滚轮一动改偏移、重画。
    """

    def __init__(self, parent, items, on_commit):
        super().__init__(parent)
        self._items = list(items)  # [(名字, 当前文本, 来自哪个文件)]
        self._on_commit = on_commit
        self._offset = 0
        self._hover = -1
        self._editor = None
        self._editing = -1
        self.setMouseTracking(True)

    def _max_offset(self):
        return max(0, len(self._items) * PARAM_ROW_H - self.height())

    def _index_at(self, pos):
        if not self.rect().contains(pos.toPoint()):
            return -1
        index = int((pos.y() + self._offset) // PARAM_ROW_H)
        return index if 0 <= index < len(self._items) else -1

    def wheelEvent(self, event):
        step = PARAM_ROW_H * 3
        self._commit()  # 正在改的那行先落下来，别一滚就丢了
        self._offset += -step if event.angleDelta().y() > 0 else step
        self._offset = max(0, min(self._max_offset(), self._offset))
        self.update()

    def mouseMoveEvent(self, event):
        index = self._index_at(event.position())
        if index != self._hover:
            self._hover = index
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        self._hover = -1
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        index = self._index_at(event.position())
        if index >= 0 and event.button() == Qt.MouseButton.LeftButton:
            self._open_editor(index)
        super().mousePressEvent(event)

    def _open_editor(self, index):
        print(f"[UI] 打开常量编辑 {index}")
        self._commit()  # 上一行还在改就先存掉，再开新的
        _, text, _ = self._items[index]
        top = index * PARAM_ROW_H - self._offset
        editor = QLineEdit(self)
        editor.setText(text)
        editor.setGeometry(int(self.width() * 0.38), top + 1, int(self.width() * 0.58), PARAM_ROW_H - 2)
        editor.show()
        editor.setFocus()
        editor.selectAll()
        editor.returnPressed.connect(self._commit)
        editor.editingFinished.connect(self._commit)
        self._editor = editor
        self._editing = index

    def _close_editor(self):
        if self._editor is None:
            return
        editor, self._editor, self._editing = self._editor, None, -1
        editor.hide()
        editor.deleteLater()

    def _commit(self):
        print("[SETTINGS] 提交常量修改")
        if self._editor is None:
            return
        text = self._editor.text().strip()
        index = self._editing
        self._close_editor()
        if index < 0 or index >= len(self._items) or not text:
            self.update()
            return
        name, _, source = self._items[index]
        self._items[index] = (name, text, source)
        self._on_commit(name, text)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        painter.setClipRect(self.rect())

        first = max(0, self._offset // PARAM_ROW_H)
        last = min(len(self._items), first + self.height() // PARAM_ROW_H + 2)
        name_font = QFont(TEXT_FAMILY, 9)
        value_font = QFont(TEXT_FAMILY, 9)

        for i in range(first, last):
            name, text, _ = self._items[i]
            top = i * PARAM_ROW_H - self._offset
            row = QRectF(0, top, self.width(), PARAM_ROW_H)

            if i == self._hover:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(255, 255, 255, 14))
                painter.drawRoundedRect(row.adjusted(0, 2, 0, -2), 7, 7)

            painter.setFont(name_font)
            painter.setPen(QColor(176, 192, 208, 225))
            painter.drawText(
                row.adjusted(12, 0, 0, 0),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                name,
            )
            painter.setFont(value_font)
            painter.setPen(QColor(232, 240, 246, 235))
            painter.drawText(
                QRectF(self.width() * 0.38, top, self.width() * 0.60, PARAM_ROW_H),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                text,
            )

        # 右边一条细滚动条，只有内容超出一屏时才画
        if self._max_offset() > 0:
            track = QRectF(self.width() - 4, 0, 3, self.height())
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, 18))
            painter.drawRoundedRect(track, 1.5, 1.5)
            span = self.height() / (len(self._items) * PARAM_ROW_H)
            thumb_h = max(24.0, self.height() * span)
            thumb_y = (self.height() - thumb_h) * (self._offset / self._max_offset())
            painter.setBrush(QColor(255, 255, 255, 60))
            painter.drawRoundedRect(QRectF(track.x(), thumb_y, 3, thumb_h), 1.5, 1.5)


def read_constants():
    """高级操作页那张常量表：直接读 config/params.json，节名当来源显示。

    代码里不再留任何默认值，改哪个常量都是改 config 下的那份 JSON。
    """
    print("[Config/ING] reading constants from config/params.json")
    out = []
    for section, table in _conf.all_params().items():
        for name, value in table.items():
            if isinstance(value, bool):
                text = "true" if value else "false"
            elif isinstance(value, (int, float)):
                text = repr(value)
            elif isinstance(value, str):
                text = value
            else:
                continue  # 列表、字典这类结构不进这张表
            out.append((name, text, section))
    print(f"[Config/ED] listed {len(out)} constants from config")
    return out


class AdvancedPage(BasePage):
    """高级操作：三个开关 + 一个快捷键 + 一屏能滚的常量表。"""

    def __init__(self, parent, cfg, on_change, window=None):
        super().__init__(parent, "高级操作")
        self._cfg = cfg
        self._on_change = on_change
        self._win = window
        self._toggles = {}

        for key, _, _ in ADV_ITEMS:
            toggle = Toggle(bool(cfg.get(key, False)), self)
            toggle.toggled.connect(lambda value, k=key: self._on_toggle(k, value))
            self._toggles[key] = toggle
            self._movers[key] = (toggle, 0, 0, TOGGLE_W, TOGGLE_H)

        # 日志语言 / 朗读引擎 / 音色：三个下拉，选项随引擎变
        self._choices = {}
        for key, _, _ in CHOICE_ITEMS:
            widget = Choice(self._choice_text(key), self)
            widget.clicked.connect(lambda k=key: self._open_choice(k))
            self._choices[key] = widget
            self._movers[key] = (widget, 0, 0, CHOICE_W, 30)

        self._hotkey = HotkeyField(self, cfg.get("hotkey", ""))
        self._hotkey.changed.connect(self._on_hotkey)
        self._movers["hotkey"] = (self._hotkey, 0, 0, HOTKEY_W, HOTKEY_H)

        saved = cfg.get("params") or {}
        items = []
        for name, text, source in read_constants():
            items.append((name, str(saved.get(name, text)), source))
        self._params = ParamList(self, items, self._on_param)
        self._movers["params"] = (self._params, 0, 0, 0, 0)
        self._relayout()

    # ---------------- 写入 ----------------
    def _on_toggle(self, key, value):
        print(f"[SETTINGS] 高级开关 {key} = {value}")
        self._cfg[key] = value
        self._on_change(key, value)  # 先把配置落盘，日志开关要按盘上的值判断
        if key == "debug log":
            self._apply_log(value)

    def _apply_log(self, value):
        """调试日志一开一关就地生效：设置窗自己这份立刻装/卸。"""
        print(f"[LOG] 调试日志 {'开' if value else '关'}")
        mod = logbook_module()
        if mod is None:
            return
        if value:
            mod.setup("Settings")
        else:
            mod.stop()

    def _on_hotkey(self, text):
        print(f"[KEY] 快捷键改为 {text}")
        self._cfg["hotkey"] = text
        self._on_change("hotkey", text)

    def _on_param(self, name, text):
        print(f"[SETTINGS] 常量 {name} = {text!r}")
        table = self._cfg.get("params")
        if not isinstance(table, dict):
            table = {}
            self._cfg["params"] = table
        table[name] = text
        self._on_change("params", table)

    # ---------------- 下拉：日志语言 / 朗读 ----------------
    def _choice_text(self, key):
        """下拉里显示什么：语言存原名，引擎存原名，音色存 id/语音名，显示成人能读的。"""
        if key == "log language":
            return str(self._cfg.get("log language") or "English")
        mod = tts_module()
        if key == "tts engine":
            return str(self._cfg.get("tts engine") or "系统自带")
        engine = str(self._cfg.get("tts engine") or "系统自带")
        voice = str(self._cfg.get("tts voice") or "")
        if key == "local voice":
            table = getattr(mod, "LOCAL_VOICES", {}) if mod is not None else {}
            name = str(self._cfg.get("local voice") or "")
            if name not in table:
                name = getattr(mod, "LOCAL_VOICE", "晓晓") if mod is not None else "晓晓"
            return f"{name} · 断网时用"
        if engine == "Edge TTS":
            return mod.edge_voice_label(voice) if mod else (voice or "晓晓")
        if mod is not None and engine == getattr(mod, "LOCAL_ENGINE", "本地离线"):
            table = getattr(mod, "LOCAL_VOICES", {})
            name = voice if voice in table else getattr(mod, "LOCAL_VOICE", "晓晓")
            return f"{name} · 本地女声（离线）"
        return voice or "系统默认"

    def _open_choice(self, key):
        if self._win is None:
            return
        try:
            if self._win._popup is not None:  # 上一个还开着就先收掉，别叠一块
                self._win._popup.close()
        except RuntimeError:
            pass
        self._win._popup = None

        mod = None
        if key == "log language":
            # 日志语言不依赖嗓子那套：中文 / English 两选一
            lang_mod = i18n_module()
            options = list(getattr(lang_mod, "UI_LANGUAGES", ("中文", "English")))
            values = list(options)
            now = str(self._cfg.get("log language") or "English")
        else:
            mod = tts_module()
            if mod is None:
                return
            if key == "tts engine":
                options = list(mod.ENGINES)
                values = list(mod.ENGINES)
                now = str(self._cfg.get("tts engine") or "系统自带")
            elif key == "local voice":
                # 断网那一档用哪个本地女声；现在只有小丫一个，留着这条方便以后加
                options = list(getattr(mod, "LOCAL_VOICES", {"小丫": 0}))
                values = list(options)
                now = str(self._cfg.get("local voice") or getattr(mod, "LOCAL_VOICE", "晓晓"))
                if now not in values:
                    now = values[0]
            else:
                engine = str(self._cfg.get("tts engine") or "系统自带")
                if engine == "Edge TTS":
                    options = [label for label, _ in mod.EDGE_VOICES]
                    values = [value for _, value in mod.EDGE_VOICES]
                    now = mod.edge_voice(self._cfg)
                elif engine == "系统自带":
                    options = mod.system_voices()
                    values = list(options)
                    now = str(self._cfg.get("tts voice") or options[0])
                elif engine == getattr(mod, "LOCAL_ENGINE", "本地离线"):
                    # 本地只剩 piper 小丫一个嗓子；以后加模型就在 LOCAL_VOICES 里添
                    options = list(getattr(mod, "LOCAL_VOICES", {"小丫": 0}))
                    values = list(options)
                    now = str(self._cfg.get("tts voice") or getattr(mod, "LOCAL_VOICE", "小丫"))
                    if now not in values:
                        now = values[0]
                else:
                    return  # 关着就别让人挑嗓子
        if not options:
            return
        current = values.index(now) if now in values else 0
        widget = self._choices[key]
        anchor = QRect(widget.mapTo(self._win, widget.rect().topLeft()), widget.size())
        popup = Popup(self._win, options, current, anchor)
        self._win._popup = popup

        def picked(index, k=key, vals=tuple(values), labels=tuple(options)):
            value = vals[index]
            self._cfg[k] = value
            self._on_change(k, value)
            widget.setText(labels[index])
            if k == "tts engine":
                # 换引擎之后旧音色多半用不上了，回到这套嗓子的默认
                self._cfg["tts voice"] = ""
                self._on_change("tts voice", "")
                self._choices["tts voice"].setText(self._choice_text("tts voice"))
            elif k == "log language":
                # 下一行日志就按新语言写：logbook 每次都现读配置
                print(f"[日志] 语言切换为 {value}")

        popup.picked.connect(picked)

    # ---------------- 布局 ----------------
    def _rows_bottom(self):
        return ROW_TOP + len(ADV_ITEMS) * ADV_ROW_H

    def _choice_top(self, index):
        return self._rows_bottom() + 10 + index * TTS_ROW_H

    def _hotkey_top(self):
        return self._choice_top(len(CHOICE_ITEMS)) + 12

    def _list_top(self):
        # 30 录制框 + 22 说明 + 54 分割线和两行提示，别让字压到框或第一行上
        return self._hotkey_top() + HOTKEY_H + 76

    def _relayout(self):
        width = self._content_width()
        for i, (key, _, _) in enumerate(ADV_ITEMS):
            self._movers[key] = (
                self._toggles[key],
                PAGE_PAD + width - TOGGLE_W,
                ROW_TOP + i * ADV_ROW_H + (ADV_ROW_H - TOGGLE_H) // 2,
                TOGGLE_W,
                TOGGLE_H,
            )
        for i, (key, _, _) in enumerate(CHOICE_ITEMS):
            self._movers[key] = (
                self._choices[key],
                PAGE_PAD + width - CHOICE_W,
                self._choice_top(i) + 14,
                CHOICE_W,
                30,
            )
        self._movers["hotkey"] = (
            self._hotkey,
            PAGE_PAD + width - HOTKEY_W,
            self._hotkey_top(),
            HOTKEY_W,
            HOTKEY_H,
        )
        self._movers["params"] = (
            self._params,
            PAGE_PAD,
            self._list_top(),
            width,
            max(90, self.height() - self._list_top() - 30),
        )
        super()._relayout()

    # ---------------- 绘制 ----------------
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        self._begin_paint(painter)
        self._paint_title(painter)

        label_font = QFont(TEXT_FAMILY, ROW_LABEL_PT)
        desc_font = QFont(TEXT_FAMILY, ROW_DESC_PT)
        width = self._content_width() - TOGGLE_W - 24
        centered = (ADV_ROW_H - 24) / 2

        for i, (key, name, desc) in enumerate(ADV_ITEMS):
            top = ROW_TOP + i * ADV_ROW_H
            painter.setFont(label_font)
            painter.setPen(QColor(ROW_LABEL_COLOR))
            painter.drawText(
                QRectF(PAGE_PAD, top + (10 if desc else centered), width, 24),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                T(name),
            )
            if desc:
                painter.setFont(desc_font)
                painter.setPen(QColor(ROW_DESC_COLOR))
                painter.drawText(
                    QRectF(PAGE_PAD, top + 34, width, 20),
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                    T(desc),
                )

        # 日志语言 / 朗读引擎 / 音色三行：右边是下拉，左边照旧写标题和说明
        for i, (key, name, desc) in enumerate(CHOICE_ITEMS):
            top = self._choice_top(i)
            painter.setFont(label_font)
            painter.setPen(QColor(ROW_LABEL_COLOR))
            painter.drawText(
                QRectF(PAGE_PAD, top + 8, width, 24),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                T(name),
            )
            if desc:
                painter.setFont(desc_font)
                painter.setPen(QColor(ROW_DESC_COLOR))
                painter.drawText(
                    QRectF(PAGE_PAD, top + 32, width, 20),
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                    T(desc),
                )

        # 快捷键那一行：右边是录制控件，左边照旧写标题
        hot_top = self._hotkey_top()
        painter.setFont(label_font)
        painter.setPen(QColor(ROW_LABEL_COLOR))
        painter.drawText(
            QRectF(PAGE_PAD, hot_top - 4, width, HOTKEY_H + 8),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            T("绑定快捷键"),
        )
        painter.setFont(desc_font)
        painter.setPen(QColor(ROW_DESC_COLOR))
        painter.drawText(
            QRectF(PAGE_PAD, hot_top + 32, width, 18),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            T("点右边那个框，按下想用的组合键；Esc 只取消这一次录制"),
        )

        # 分割线 + 警告 + 清单（都相对录制框往下排，别互相压）
        divider_y = hot_top + 56
        painter.setPen(QPen(QColor(255, 255, 255, 20), 1))
        painter.drawLine(
            QPointF(PAGE_PAD, divider_y),
            QPointF(PAGE_PAD + self._content_width(), divider_y),
        )

        painter.setFont(QFont(TEXT_FAMILY, 9))
        painter.setPen(QColor(240, 179, 107, 225))  # 跟主程序里的 COLOR_WARN 一个色
        painter.drawText(
            QRectF(PAGE_PAD, divider_y + 6, self._content_width(), 22),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            T("谨慎调整：下面这些是程序里的常量，直接决定动画、窗口和加载的手感。不是专业人员请不要更改。"),
        )
        painter.setPen(QColor(126, 139, 153, 160))
        painter.drawText(
            QRectF(PAGE_PAD, divider_y + 28, self._content_width(), 18),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            T("共 {} 项 · 点数值就地改 · 滚轮翻页 · 改完下次启动生效").format(
                len(self._params._items)
            ),
        )


class WakePage(BasePage):
    """唤出页：先说清楚语音方案，再给五条配置。

    说明那块不是装饰，是告诉用户这套东西吃多少资源、跑在哪、走不走网络——
    语音方案最怕的就是"不知道它在偷听什么"，写明白比藏起来强。
    """

    def __init__(self, parent, cfg, on_change):
        super().__init__(parent, "唤出")
        self._cfg = cfg
        self._on_change = on_change
        self._toggles = {}

        self._hotkey = HotkeyField(self, cfg.get("wake key", ""))
        self._hotkey.changed.connect(self._on_hotkey)
        self._movers["wake key"] = (self._hotkey, 0, 0, HOTKEY_W, HOTKEY_H)

        # 唤醒词：改完按回车（或点别处）就写进 config/ListenKeyWords.json
        self._word = Field(load_wake_word(), self._on_word, self)
        self._word.setPlaceholderText(WAKE_DEFAULT)
        self._movers["wake word"] = (self._word, 0, 0, WAKE_WORD_W, 26)

        for key, _, _ in WAKE_ITEMS:
            toggle = Toggle(bool(cfg.get(key, False)), self)
            toggle.toggled.connect(lambda value, k=key: self._on_toggle(k, value))
            self._toggles[key] = toggle
            self._movers[key] = (toggle, 0, 0, TOGGLE_W, TOGGLE_H)

        self._relayout()

    # ---------------- 写入 ----------------
    def _on_toggle(self, key, value):
        print(f"[SETTINGS] 唤出开关 {key} = {value}")
        self._cfg[key] = value
        self._on_change(key, value)

    def _on_hotkey(self, text):
        print(f"[KEY] 唤醒键改为 {text}")
        self._cfg["wake key"] = text
        self._on_change("wake key", text)

    def _on_word(self, text, widget=None):
        """唤醒词：落盘两份（ListenKeyWords.json + 主配置），把清洗过的结果回填输入框。"""
        print(f"[WAKE] 唤醒词改为 {text!r}")
        word = save_wake_word(text)
        if widget is not None and widget.text() != word:
            widget.setText(word)
        self._cfg["wake word"] = word
        self._on_change("wake word", word)

    # ---------------- 布局 ----------------
    def _rows_top(self):
        return ROW_TOP + WAKE_CARD_H + 14

    def _relayout(self):
        width = self._content_width()
        top = self._rows_top()
        self._movers["wake word"] = (
            self._word,
            PAGE_PAD + width - WAKE_WORD_W,
            top + (WAKE_ROW_H - 26) // 2,
            WAKE_WORD_W,
            26,
        )
        self._movers["wake key"] = (
            self._hotkey,
            PAGE_PAD + width - HOTKEY_W,
            top + WAKE_ROW_H + (WAKE_ROW_H - HOTKEY_H) // 2,
            HOTKEY_W,
            HOTKEY_H,
        )
        for i, (key, _, _) in enumerate(WAKE_ITEMS):
            self._movers[key] = (
                self._toggles[key],
                PAGE_PAD + width - TOGGLE_W,
                top + (i + 2) * WAKE_ROW_H + (WAKE_ROW_H - TOGGLE_H) // 2,
                TOGGLE_W,
                TOGGLE_H,
            )
        super()._relayout()

    # ---------------- 绘制 ----------------
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        self._begin_paint(painter)
        self._paint_title(painter)

        width = self._content_width()
        label_font = QFont(TEXT_FAMILY, ROW_LABEL_PT)
        desc_font = QFont(TEXT_FAMILY, ROW_DESC_PT)

        # 方案说明卡片
        card = QRectF(PAGE_PAD, ROW_TOP, width, WAKE_CARD_H)
        painter.setPen(QPen(QColor(255, 255, 255, 22), 1))
        painter.setBrush(QColor(255, 255, 255, 8))
        painter.drawRoundedRect(card.adjusted(0.5, 0.5, -0.5, -0.5), 12, 12)

        painter.setFont(QFont(TEXT_FAMILY, 10))
        painter.setPen(QColor(124, 247, 208, 235))
        painter.drawText(
            card.adjusted(18, 14, -18, 0),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop,
            T("唤醒词怎么工作"),
        )

        painter.setFont(desc_font)
        painter.setPen(QColor(176, 192, 208, 225))
        lines = [
            "只用 SenseVoice 一个模型：int8 230 MB，纯 CPU，不联网。",
            "整句说完（静 1 秒）才解一次，平时几乎不占 CPU。",
            "中文错字率约 8%，比 Vosk 小模型的 23% 少错三分之二。",
            "解出来的字里带唤醒词才算叫它，没带就当没听见。",
        ]
        for i, line in enumerate(lines):
            painter.drawText(
                QRectF(PAGE_PAD + 18, ROW_TOP + 42 + i * 22, width - 36, 20),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                T(line),
            )

        # 六条配置
        top = self._rows_top()
        centered = (WAKE_ROW_H - 24) / 2
        rows = [
            ("wake word", "唤醒词", "说完这个词它才醒，改完立刻生效"),
            ("wake key", "唤醒键", "点右边绑个组合键，按下即唤出"),
        ] + list(WAKE_ITEMS)
        for i, (key, name, desc) in enumerate(rows):
            row_top = top + i * WAKE_ROW_H
            # 右边控件的宽度不一样，文字得让开最宽的那个
            right = (
                WAKE_WORD_W
                if key == "wake word"
                else (HOTKEY_W if key == "wake key" else TOGGLE_W)
            )
            painter.setFont(label_font)
            painter.setPen(QColor(ROW_LABEL_COLOR))
            painter.drawText(
                QRectF(PAGE_PAD, row_top + (10 if desc else centered), width - right - 24, 24),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                T(name),
            )
            if desc:
                painter.setFont(desc_font)
                painter.setPen(QColor(ROW_DESC_COLOR))
                painter.drawText(
                    QRectF(PAGE_PAD, row_top + 34, width - right - 24, 20),
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                    T(desc),
                )


class AppearancePage(BasePage):
    """外观页：四个主题，卡片本身就把效果画出来，不用点进去才知道长什么样。

    卡片是页面自己画的（不是子控件），这样切页时的缩放、飘升对它一样生效，
    不然卡片会像贴纸一样浮在动画外面。唯一真正的子控件是"选择视频"按钮。
    """

    def __init__(self, parent, cfg, on_change, window=None):
        super().__init__(parent, "外观")
        self._cfg = cfg
        self._on_change = on_change
        self._win = window
        self._hover = -1
        self.setMouseTracking(True)

        # 界面语言：中文 / English，摆在主题上面第一行。
        # 页面上所有的字都是现画的，所以一换语言、重画一遍就全变了。
        self._lang = Choice(str(cfg.get("language") or "中文"), self)
        self._lang.clicked.connect(self._open_language)
        self._movers["language"] = (self._lang, 0, 0, CHOICE_W, 30)

        self._pick = QPushButton(T("选择视频"), self)
        self._pick.setCursor(Qt.CursorShape.PointingHandCursor)
        self._pick.setFont(QFont(TEXT_FAMILY, 9))
        self._pick.setStyleSheet(
            "QPushButton{background:rgba(255,255,255,14);border:1px solid rgba(255,255,255,28);"
            "border-radius:8px;color:#DEE8F0;padding:4px 10px;}"
            "QPushButton:hover{background:rgba(255,255,255,26);border:1px solid rgba(74,227,138,140);}"
            "QPushButton:pressed{background:rgba(74,227,138,60);}"
        )
        self._pick.clicked.connect(self._choose_video)
        self._movers["theme video"] = (self._pick, 0, 0, 96, THEME_PATH_H)

        # 字号：小窗那块答案、全屏看板的正文各一个。拖完写进配置，
        # 主窗口那边每两秒读一次配置，不用重启就换字号。
        self._answer_pt = Stepper(
            int(cfg.get("answer pt", 10)), FONT_PT_MIN, FONT_PT_MAX, self
        )
        self._answer_pt.changed.connect(lambda v: self._set_pt("answer pt", v))
        self._board_pt = Stepper(
            int(cfg.get("board pt", 15)), FONT_PT_MIN, FONT_PT_MAX, self
        )
        self._board_pt.changed.connect(lambda v: self._set_pt("board pt", v))
        self._movers["answer pt"] = (self._answer_pt, 0, 0, STEP_W, STEP_H)
        self._movers["board pt"] = (self._board_pt, 0, 0, STEP_W, STEP_H)

        # ---- Ultra：窗口背景 ----
        # 渐变是白送的底；纯色、图片、透明、毛玻璃四个是真能换的。
        self._bg_hover = -1
        self._swatch_hover = -1
        self._bg_pick = QPushButton(T("选择图片"), self)
        self._bg_pick.setCursor(Qt.CursorShape.PointingHandCursor)
        self._bg_pick.setFont(QFont(TEXT_FAMILY, 9))
        self._bg_pick.setStyleSheet(self._pick.styleSheet())
        self._bg_pick.clicked.connect(self._choose_backdrop_image)
        self._movers["backdrop image"] = (self._bg_pick, 0, 0, 96, THEME_PATH_H)

        self._dim = Stepper(int(cfg.get("backdrop dim", 35)), 0, 90, self, suffix="%")
        self._dim.changed.connect(self._set_dim)
        self._movers["backdrop dim"] = (self._dim, 0, 0, STEP_W, STEP_H)

        self._relayout()
        self._refresh()

    # ---------------- 界面语言 ----------------
    def _open_language(self):
        """界面语言：中文 / English。选完立刻整窗重画，不用重启。"""
        if self._win is None:
            return
        try:
            if self._win._popup is not None:
                self._win._popup.close()
        except RuntimeError:
            pass
        self._win._popup = None

        mod = i18n_module()
        options = list(getattr(mod, "UI_LANGUAGES", ("中文", "English")))
        now = str(self._cfg.get("language") or "中文")
        current = options.index(now) if now in options else 0
        anchor = QRect(
            self._lang.mapTo(self._win, self._lang.rect().topLeft()), self._lang.size()
        )
        popup = Popup(self._win, options, current, anchor)
        self._win._popup = popup

        def picked(index, opts=tuple(options)):
            value = opts[index]
            self._cfg["language"] = value
            self._on_change("language", value)
            self._lang.setText(value)
            self._win.apply_language()

        popup.picked.connect(picked)

    # ---------------- 写入 ----------------
    def _choose_video(self):
        start = self._cfg.get("theme video") or ""
        path, _ = QFileDialog.getOpenFileName(
            self, T("选一个视频当背景"), start, "视频 (*.mp4 *.mov *.m4v *.mkv *.webm *.avi)"
        )
        if not path:
            return
        self._cfg["theme video"] = path
        self._cfg["theme"] = "自定义 MP4"
        self._on_change("theme video", path)
        print(f"[THEME] 换背景视频：{path}")
        self.update()

    def apply_language(self):
        """语言换了：按钮上的死字得重设一遍，画出来的字重画就自动跟上。"""
        self._pick.setText(T("选择视频"))
        self._bg_pick.setText(T("选择图片"))
        self.update()

    def _set_pt(self, key, value):
        """字号改一档：立刻写配置，主窗口那边跟着刷新。"""
        print(f"[UI] 字号：{key} = {value}pt")
        self._cfg[key] = int(value)
        self._on_change(key, int(value))
        self.update()

    def _set_theme(self, name):
        print(f"[THEME] 选中主题 {name}")
        self._cfg["theme"] = name
        self._on_change("theme", name)
        self._refresh()
        self.update()

    def _refresh(self):
        """只有选中"自定义 MP4"时，选文件那行才有意义；图片背景同理。"""
        active = self._cfg.get("theme", "默认") == "自定义 MP4"
        self._pick.setEnabled(active)
        self._pick.setVisible(active)

        mode = self._backdrop()
        self._bg_pick.setVisible(mode == "图片")
        # 暗度只对图片 / 透明 / 毛玻璃有意义，渐变和纯色是本来就不透的底
        self._dim.setVisible(mode in ("图片", "透明", "毛玻璃"))

    # ---------------- Ultra：窗口背景 ----------------
    def _backdrop(self):
        mode = str(self._cfg.get("backdrop") or BACKDROP_MODES[0])
        return mode if mode in BACKDROP_MODES else BACKDROP_MODES[0]

    def _set_backdrop(self, name):
        """换背景模式：写配置，主窗口两秒内自己跟上。"""
        print(f"[BG] 选中窗口背景 {name}")
        self._cfg["backdrop"] = name
        self._on_change("backdrop", name)
        self._refresh()
        self.update()

    def _set_backdrop_color(self, color):
        print(f"[BG] 背景色 {color}")
        self._cfg["backdrop color"] = color
        self._on_change("backdrop color", color)
        self.update()

    def _set_dim(self, value):
        print(f"[BG] 背景暗度 {value}%")
        self._cfg["backdrop dim"] = int(value)
        self._on_change("backdrop dim", int(value))
        self.update()

    def _choose_backdrop_image(self):
        start = self._cfg.get("backdrop image") or ""
        path, _ = QFileDialog.getOpenFileName(
            self, T("选一张图铺满窗口"), start, "图片 (*.png *.jpg *.jpeg *.bmp *.webp)"
        )
        if not path:
            return
        self._cfg["backdrop image"] = path
        self._cfg["backdrop"] = "图片"
        self._on_change("backdrop image", path)
        print(f"[BG] 换背景图：{path}")
        self._refresh()
        self.update()

    # ---------------- 命中测试 ----------------
    def _cards_top(self):
        """语言那行先占一格，四张主题卡片从它下面开始排。"""
        return ROW_TOP + LANG_ROW_H

    def _font_rows_top(self):
        """字号那两行排在视频路径下面，留一段呼吸。"""
        return (
            self._cards_top()
            + len(THEMES) * (THEME_CARD_H + THEME_GAP)
            + THEME_PATH_TOP_GAP
            + THEME_PATH_H
            + 40
        )

    def _bg_top(self):
        """窗口背景那块：排在字号两行下面，留一段呼吸。"""
        return self._font_rows_top() + 2 * FONT_ROW_H + 28

    def _bg_cards_top(self):
        """"窗口背景"标题下面一行就是五张横排卡片。"""
        return self._bg_top() + 34

    def _bg_card_w(self):
        return (self._content_width() - BG_CARD_GAP * (len(BACKDROP_MODES) - 1)) / len(
            BACKDROP_MODES
        )

    def _bg_card_rect(self, index):
        width = self._bg_card_w()
        return QRectF(
            PAGE_PAD + index * (width + BG_CARD_GAP), self._bg_cards_top(), width, BG_CARD_H
        )

    def _bg_row_top(self):
        """卡片下面那一行：纯色时是色板，图片时是"选择图片"。"""
        return self._bg_cards_top() + BG_CARD_H + 12

    def _dim_row_top(self):
        """暗度那一行再往下一点，色板和它不打架。"""
        return self._bg_row_top() + 38

    def _swatch_rect(self, index):
        return QRectF(
            PAGE_PAD + index * (BG_SWATCH + BG_SWATCH_GAP),
            self._bg_row_top(),
            BG_SWATCH,
            BG_SWATCH,
        )

    def _bg_index_at(self, pos):
        point = self._to_content(pos)
        for i in range(len(BACKDROP_MODES)):
            if self._bg_card_rect(i).contains(point):
                return i
        return -1

    def _swatch_at(self, pos):
        point = self._to_content(pos)
        for i in range(len(BACKDROP_COLORS)):
            if self._swatch_rect(i).adjusted(-3, -3, 3, 3).contains(point):
                return i
        return -1

    def _card_rect(self, index):
        top = self._cards_top() + index * (THEME_CARD_H + THEME_GAP)
        return QRectF(PAGE_PAD, top, self._content_width(), THEME_CARD_H)

    def _to_content(self, pos):
        """把窗口坐标反算回内容坐标：动画期间页面被缩放、位移过，不做这步点不准。"""
        px, py = self.width() / 2, self.height() / 2
        s = self._depth or 1.0
        return QPointF(
            (pos.x() - self._shift_x - px) / s + px,
            (pos.y() - self._rise - py) / s + py,
        )

    def _index_at(self, pos):
        point = self._to_content(pos)
        for i in range(len(THEMES)):
            if self._card_rect(i).contains(point):
                return i
        return -1

    def mouseMoveEvent(self, event):
        index = self._index_at(event.position())
        bg_index = self._bg_index_at(event.position())
        swatch = self._swatch_at(event.position()) if self._backdrop() == "纯色" else -1
        if (index, bg_index, swatch) != (self._hover, self._bg_hover, self._swatch_hover):
            self._hover = index
            self._bg_hover = bg_index
            self._swatch_hover = swatch
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        if (self._hover, self._bg_hover, self._swatch_hover) != (-1, -1, -1):
            self._hover = -1
            self._bg_hover = -1
            self._swatch_hover = -1
            self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            index = self._index_at(event.position())
            if index >= 0:
                self._set_theme(THEMES[index][0])
            bg_index = self._bg_index_at(event.position())
            if bg_index >= 0:
                self._set_backdrop(BACKDROP_MODES[bg_index])
            if self._backdrop() == "纯色":
                swatch = self._swatch_at(event.position())
                if swatch >= 0:
                    self._set_backdrop_color(BACKDROP_COLORS[swatch])
        super().mousePressEvent(event)

    # ---------------- 布局 ----------------
    def _relayout(self):
        width = self._content_width()
        self._movers["language"] = (
            self._lang,
            PAGE_PAD + width - CHOICE_W,
            ROW_TOP + 16,
            CHOICE_W,
            30,
        )
        y = self._cards_top() + len(THEMES) * (THEME_CARD_H + THEME_GAP) + THEME_PATH_TOP_GAP
        self._movers["theme video"] = (
            self._pick,
            PAGE_PAD + width - 96,
            y - 2,
            96,
            THEME_PATH_H,
        )
        font_y = self._font_rows_top()
        self._movers["answer pt"] = (
            self._answer_pt,
            PAGE_PAD + width - STEP_W,
            font_y + 14,
            STEP_W,
            STEP_H,
        )
        self._movers["board pt"] = (
            self._board_pt,
            PAGE_PAD + width - STEP_W,
            font_y + FONT_ROW_H + 14,
            STEP_W,
            STEP_H,
        )
        self._movers["backdrop image"] = (
            self._bg_pick,
            PAGE_PAD + width - 96,
            self._bg_row_top() - 2,
            96,
            THEME_PATH_H,
        )
        self._movers["backdrop dim"] = (
            self._dim,
            PAGE_PAD + width - STEP_W,
            self._dim_row_top() + 14,
            STEP_W,
            STEP_H,
        )
        super()._relayout()

    # ---------------- 绘制 ----------------
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        self._begin_paint(painter)
        self._paint_title(painter)

        current = self._cfg.get("theme", "默认")
        label_font = QFont(TEXT_FAMILY, ROW_LABEL_PT)
        desc_font = QFont(TEXT_FAMILY, ROW_DESC_PT)
        width = self._content_width()

        # 最上面那行：界面语言。右边是下拉，左边写标题和说明
        painter.setFont(label_font)
        painter.setPen(QColor(ROW_LABEL_COLOR))
        painter.drawText(
            QRectF(PAGE_PAD, ROW_TOP + 12, width - CHOICE_W - 24, 24),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            T("界面语言"),
        )
        painter.setFont(desc_font)
        painter.setPen(QColor(ROW_DESC_COLOR))
        painter.drawText(
            QRectF(PAGE_PAD, ROW_TOP + 36, width - CHOICE_W - 24, 20),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            T("整个窗口的文案都换成这种语言；日志语言在高级里单独选"),
        )

        for i, (name, desc) in enumerate(THEMES):
            card = self._card_rect(i)
            picked = name == current
            hovered = i == self._hover

            if picked:
                painter.setPen(QPen(QColor(255, 255, 255, 70), 1.2))
                painter.setBrush(QColor(255, 255, 255, 20))
            else:
                painter.setPen(QPen(QColor(255, 255, 255, 40 if hovered else 18), 1))
                painter.setBrush(QColor(255, 255, 255, 14 if hovered else 6))
            painter.drawRoundedRect(card.adjusted(0.5, 0.5, -0.5, -0.5), 14, 14)

            preview = QRectF(
                card.x() + 14,
                card.center().y() - THEME_PREVIEW / 2,
                THEME_PREVIEW,
                THEME_PREVIEW,
            )
            self._paint_preview(painter, preview, i, picked)

            painter.setFont(label_font)
            painter.setPen(QColor(238, 245, 250) if picked else QColor(210, 220, 228))
            painter.drawText(
                QRectF(preview.right() + 16, card.y() + 20, card.width() - 150, 22),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                T(name),
            )
            painter.setFont(desc_font)
            painter.setPen(QColor(148, 162, 175) if picked else QColor(ROW_DESC_COLOR))
            painter.drawText(
                QRectF(preview.right() + 16, card.y() + 44, card.width() - 150, 20),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                T(desc),
            )

            # 已选中的那个，右边描一个小对勾
            if picked:
                cx, cy = card.right() - 26, card.center().y()
                pen = QPen(QColor(74, 227, 138, 235), 1.8)
                pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                painter.setPen(pen)
                painter.drawLine(QPointF(cx - 5, cy), QPointF(cx - 1, cy + 4))
                painter.drawLine(QPointF(cx - 1, cy + 4), QPointF(cx + 6, cy - 5))

        # 视频路径那行：没选主题时整行淡下去，但还留着，用户知道有这么个东西
        active = current == "自定义 MP4"
        path = self._cfg.get("theme video") or T("还没选视频")
        painter.setFont(QFont(TEXT_FAMILY, ROW_LABEL_PT))
        color = QColor(ROW_LABEL_COLOR) if active else QColor(ROW_LABEL_COLOR)
        if not active:
            color.setAlpha(110)
        painter.setPen(color)
        y = self._cards_top() + len(THEMES) * (THEME_CARD_H + THEME_GAP) + THEME_PATH_TOP_GAP
        painter.drawText(
            QRectF(PAGE_PAD, y, self._content_width() - 116, THEME_PATH_H),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            T("视频文件"),
        )

        painter.setFont(desc_font)
        dim = QColor(148, 162, 175, 235 if active else 120)
        painter.setPen(dim)
        painter.drawText(
            QRectF(PAGE_PAD, y + THEME_PATH_H + 2, self._content_width(), 20),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            path,
        )

        # 字号那两行：左边名字 + 一句说明，右边是加减
        font_y = self._font_rows_top()
        for i, (name, desc) in enumerate(
            (
                ("小窗答案字号", "小窗里那段回答的字号；字多了会自动出滚动条"),
                ("看板正文字号", "摊成全屏看板时正文的字号"),
            )
        ):
            top = font_y + i * FONT_ROW_H
            painter.setFont(label_font)
            painter.setPen(QColor(ROW_LABEL_COLOR))
            painter.drawText(
                QRectF(PAGE_PAD, top + 10, width - STEP_W - 24, 24),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                T(name),
            )
            painter.setFont(desc_font)
            painter.setPen(QColor(ROW_DESC_COLOR))
            painter.drawText(
                QRectF(PAGE_PAD, top + 34, width - STEP_W - 24, 20),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                T(desc),
            )

        # ---- Ultra：窗口背景 ----
        self._paint_backdrop_block(painter, label_font, desc_font)

    def _paint_backdrop_block(self, painter, label_font, desc_font):
        """窗口背景：五张横排小卡 + 纯色色板 / 选图 + 暗度。

        这组管的是整扇窗口的底（渐变 / 纯色 / 图片 / 透明 / 毛玻璃），
        跟上面那四张"圆核主题"不是一回事：主题管中间那颗球，背景管整块玻璃。
        """
        width = self._content_width()
        mode = self._backdrop()
        top = self._bg_top()

        painter.setFont(label_font)
        painter.setPen(QColor(ROW_LABEL_COLOR))
        painter.drawText(
            QRectF(PAGE_PAD, top, width, 24),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            T("窗口背景"),
        )

        hint = {
            "渐变": "内置深蓝渐变，左上一点极光",
            "纯色": "纯色打底，最省显卡",
            "图片": "自己的图铺满窗口，可压暗到看得清字",
            "透明": "背景全透，文字直接浮在桌面上",
            "毛玻璃": "Windows 亚克力，背后的东西糊一层",
        }.get(mode, "")
        painter.setFont(desc_font)
        painter.setPen(QColor(ROW_DESC_COLOR))
        painter.drawText(
            QRectF(PAGE_PAD, top + 2, width, 22),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            T(hint),
        )

        for i, name in enumerate(BACKDROP_MODES):
            card = self._bg_card_rect(i)
            picked = name == mode
            hovered = i == self._bg_hover
            if picked:
                painter.setPen(QPen(QColor(255, 255, 255, 70), 1.2))
                painter.setBrush(QColor(255, 255, 255, 20))
            else:
                painter.setPen(QPen(QColor(255, 255, 255, 40 if hovered else 18), 1))
                painter.setBrush(QColor(255, 255, 255, 14 if hovered else 6))
            painter.drawRoundedRect(card.adjusted(0.5, 0.5, -0.5, -0.5), 12, 12)

            preview = QRectF(card.x() + 10, card.y() + 7, card.width() - 20, 31)
            self._paint_backdrop_preview(painter, preview, i, picked)

            painter.setFont(desc_font)
            painter.setPen(QColor(238, 245, 250) if picked else QColor(ROW_DESC_COLOR))
            painter.drawText(
                QRectF(card.x(), preview.bottom() + 2, card.width(), 18),
                Qt.AlignmentFlag.AlignCenter,
                T(name),
            )

        if mode == "纯色":
            now = str(self._cfg.get("backdrop color") or BACKDROP_COLORS[0]).lower()
            for i, color in enumerate(BACKDROP_COLORS):
                rect = self._swatch_rect(i)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(color))
                painter.drawRoundedRect(rect, 7, 7)
                if color.lower() == now:
                    painter.setPen(QPen(QColor(255, 255, 255), 1.8))
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    painter.drawRoundedRect(rect.adjusted(-2, -2, 2, 2), 8, 8)
                elif i == self._swatch_hover:
                    painter.setPen(QPen(QColor(255, 255, 255, 90), 1.2))
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    painter.drawRoundedRect(rect.adjusted(-2, -2, 2, 2), 8, 8)

        if mode == "图片":
            path = self._cfg.get("backdrop image") or T("还没选图片")
            painter.setFont(desc_font)
            painter.setPen(QColor(148, 162, 175, 220))
            painter.drawText(
                QRectF(PAGE_PAD, self._bg_row_top(), width - 116, THEME_PATH_H),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                path,
            )

        if mode in ("图片", "透明", "毛玻璃"):
            y = self._dim_row_top()
            painter.setFont(label_font)
            painter.setPen(QColor(ROW_LABEL_COLOR))
            painter.drawText(
                QRectF(PAGE_PAD, y + 10, width - STEP_W - 24, 24),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                T("背景暗度"),
            )
            painter.setFont(desc_font)
            painter.setPen(QColor(ROW_DESC_COLOR))
            painter.drawText(
                QRectF(PAGE_PAD, y + 34, width - STEP_W - 24, 20),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                T("越高字越清楚，0% 就是纸一样透"),
            )

    def _paint_backdrop_preview(self, painter, rect, index, picked):
        """五张背景卡里那个小样：把真实效果缩成一块 34 像素高的预览。"""
        painter.save()
        painter.setClipRect(rect)
        path = QPainterPath()
        path.addRoundedRect(rect, 7, 7)
        painter.setClipPath(path, Qt.ClipOperation.IntersectClip)

        if index == 0:  # 渐变
            fill = QLinearGradient(rect.topLeft(), rect.bottomRight())
            fill.setColorAt(0.0, QColor("#0A0F1E"))
            fill.setColorAt(0.55, QColor("#0E1526"))
            fill.setColorAt(1.0, QColor("#121A2E"))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(fill)
            painter.drawRect(rect)
            glow = QRadialGradient(rect.topLeft() + QPointF(14, 6), 40)
            glow.setColorAt(0.0, QColor(124, 247, 208, 90))
            glow.setColorAt(1.0, QColor(91, 209, 255, 0))
            painter.setBrush(glow)
            painter.drawRect(rect)
        elif index == 1:  # 纯色
            color = QColor(str(self._cfg.get("backdrop color") or BACKDROP_COLORS[0]))
            if not color.isValid():
                color = QColor(BACKDROP_COLORS[0])
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color)
            painter.drawRect(rect)
            glow = QRadialGradient(rect.topLeft() + QPointF(14, 6), 40)
            glow.setColorAt(0.0, QColor(124, 247, 208, 70))
            glow.setColorAt(1.0, QColor(91, 209, 255, 0))
            painter.setBrush(glow)
            painter.drawRect(rect)
        elif index == 2:  # 图片：远山 + 太阳
            fill = QLinearGradient(rect.topLeft(), rect.bottomLeft())
            fill.setColorAt(0.0, QColor("#1B2A46"))
            fill.setColorAt(1.0, QColor("#0B1220"))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(fill)
            painter.drawRect(rect)
            painter.setBrush(QColor(255, 214, 170, 200))
            painter.drawEllipse(QRectF(rect.right() - 16, rect.top() + 8, 8, 8))
            hills = QPainterPath()
            hills.moveTo(rect.left(), rect.bottom())
            hills.lineTo(rect.left() + rect.width() * 0.3, rect.bottom() - 12)
            hills.lineTo(rect.left() + rect.width() * 0.55, rect.bottom() - 4)
            hills.lineTo(rect.left() + rect.width() * 0.8, rect.bottom() - 15)
            hills.lineTo(rect.right(), rect.bottom() - 6)
            hills.lineTo(rect.right(), rect.bottom())
            hills.closeSubpath()
            painter.setBrush(QColor(18, 30, 48, 240))
            painter.drawPath(hills)
        elif index == 3:  # 透明：棋盘格
            cell = 7
            painter.setPen(Qt.PenStyle.NoPen)
            y = rect.top()
            row = 0
            while y < rect.bottom():
                x = rect.left() + (0 if row % 2 == 0 else cell)
                while x < rect.right():
                    painter.setBrush(QColor(255, 255, 255, 26 if (row + int(x - rect.left()) // cell) % 2 == 0 else 10))
                    painter.drawRect(QRectF(x, y, cell, cell))
                    x += cell * 2
                y += cell
                row += 1
        else:  # 毛玻璃：粉紫渐变 + 一层横向抹开的亮条
            fill = QLinearGradient(rect.topLeft(), rect.bottomRight())
            fill.setColorAt(0.0, QColor(120, 110, 200, 190))
            fill.setColorAt(0.6, QColor(80, 120, 190, 170))
            fill.setColorAt(1.0, QColor(30, 40, 80, 190))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(fill)
            painter.drawRect(rect)
            painter.setBrush(QColor(255, 255, 255, 40))
            for k in range(3):
                y = rect.top() + 8 + k * 10
                painter.drawRoundedRect(QRectF(rect.left() + 4, y, rect.width() - 8, 4), 2, 2)

        if picked:
            painter.setPen(QPen(QColor(74, 227, 138, 110), 1))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(rect, 7, 7)
        painter.restore()

    def _paint_preview(self, painter, rect, index, picked):
        """卡片里那个小样：跟主窗口里真正画的是同一套形状，缩到 56 像素。"""
        painter.save()
        painter.setClipRect(rect)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(12, 15, 19))
        painter.drawRoundedRect(rect, 9, 9)

        center = rect.center()
        core = rect.width() * 0.13

        if index == 0:  # 默认：绿核 + 一圈圆润的瓣
            painter.setBrush(QColor(74, 227, 138))
            painter.drawEllipse(center, core, core)
            painter.setBrush(QColor(74, 227, 138, 165))
            for k in range(9):
                self._blade(painter, center, k * 40.0, rect.width() * 0.24, rect.width() * 0.13, rect.width() * 0.10)
        elif index == 1:  # 桃花：粉核 + 五片花瓣
            painter.setBrush(QColor(255, 214, 226))
            painter.drawEllipse(center, core, core)
            painter.setBrush(QColor(255, 170, 200, 175))
            for k in range(5):
                self._blade(painter, center, k * 72.0 - 90, rect.width() * 0.22, rect.width() * 0.17, rect.width() * 0.15)
        elif index == 2:  # 波浪：三圈水波
            painter.setBrush(Qt.BrushStyle.NoBrush)
            for k in range(3):
                r = rect.width() * (0.15 + k * 0.09)
                pen = QPen(QColor(110, 226, 255, 210 - k * 55), 1.4)
                painter.setPen(pen)
                path = QPainterPath()
                for s in range(0, 121):
                    a = s / 120 * 6.28318
                    rr = r + rect.width() * 0.018 * math.sin(a * 5 + k * 1.2)
                    pt = QPointF(center.x() + math.cos(a) * rr, center.y() + math.sin(a) * rr)
                    path.moveTo(pt) if s == 0 else path.lineTo(pt)
                painter.drawPath(path)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(150, 233, 255))
            painter.drawEllipse(center, core * 0.8, core * 0.8)
        else:  # 自定义 MP4：一个视频框 + 播放三角
            frame = QRectF(rect.x() + 8, rect.y() + 12, rect.width() - 16, rect.height() - 24)
            painter.setBrush(QColor(255, 255, 255, 18))
            painter.setPen(QPen(QColor(255, 255, 255, 60), 1))
            painter.drawRoundedRect(frame, 5, 5)
            tri = QPainterPath()
            tri.moveTo(frame.center().x() - 4, frame.center().y() - 6)
            tri.lineTo(frame.center().x() + 6, frame.center().y())
            tri.lineTo(frame.center().x() - 4, frame.center().y() + 6)
            tri.closeSubpath()
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(246, 250, 253, 220))
            painter.drawPath(tri)

        if picked:
            painter.setPen(QPen(QColor(74, 227, 138, 90), 1))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(rect, 9, 9)
        painter.restore()

    @staticmethod
    def _blade(painter, center, angle, inner, length, width):
        """一片圆润的三角瓣：三个角全被二次曲线磨圆，看着像"胶囊尖"。

        inner 是根部离圆心的距离——故意留出空隙，花瓣才不会和核粘成一坨刺球。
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


class LogStream(QWidget):
    """日志流：一行一行从左边滑进来，前后错开一点，像选项卡那样渐出来。

    节奏是「一条条来」而不是整块一起淡：每行自己走 0.42 秒，相邻两行错开
    34ms；行多了就把错开压小，保证整屏在 1.6 秒内放完，不会看半天还没出来。
    """

    LINE_H = 21
    LINE_MS = 420
    STAGGER_MS = 34
    TOTAL_MS = 1600
    SLIDE = 26  # 从左边滑进来的距离
    STAMP_W = 92
    KIND_W = 116  # 模块那一格：Settings/ING 这种最长的也得整整齐齐放进去
    # 模块配色：同一块功能同一个色，出错一律暖橙
    KIND_COLOR = {
        "Error": (240, 179, 107),
        "Warn": (240, 179, 107),
        "Voice": (124, 247, 208),
        "Speak": (124, 247, 208),
        "Sound": (124, 247, 208),
        "Think": (158, 140, 255),
        "Model": (158, 140, 255),
        "Load": (91, 209, 255),
        "Boot": (91, 209, 255),
        "App": (91, 209, 255),
        "State": (91, 209, 255),
        "Wake": (91, 209, 255),
        "Window": (91, 209, 255),
    }

    def __init__(self, parent):
        super().__init__(parent)
        self._lines = []  # [(时间戳, 正文, 类型)]，时间戳和类型都可能为空
        self._t = 1.0
        self._anim = None
        self._step = 0.0  # 归一化后每行错开多少
        self._span = 1.0  # 归一化后单行走多久
        self._overflow = 0  # 屏幕放不下、只留在内存里的行数
        self._offset = 0  # 从末尾往前翻了多少行（滚轮）
        self.setMouseTracking(True)

    # ---------------- 内容 ----------------
    def set_lines(self, raw_lines):
        print(f"[LOG] 摆出 {len(raw_lines)} 行日志")
        parsed = []
        for raw in raw_lines:
            text = str(raw).rstrip()
            if not text:
                continue
            # 新格式：[21:22:41] [Load/ING] 正在加载模型
            head = NEW_LINE.match(text)
            if head:
                kind = head.group(2).replace("(", "").replace(")", "").strip()
                parsed.append((head.group(1), head.group(3), kind))
                continue
            # 老日志（改格式之前写下的）：21:22:41.231 正文
            old, _, rest = text.partition(" ")
            if re.fullmatch(r"\d{2}:\d{2}:\d{2}\.\d{3}", old):
                parsed.append((old, rest, ""))
            else:
                parsed.append(("", text, ""))
        self._lines = parsed
        self._offset = 0
        self._animate()

    def clear(self):
        self._stop()
        self._lines = []
        self._t = 1.0
        self._overflow = 0
        self._offset = 0
        self.update()

    def _capacity(self):
        return max(1, (self.height() - 6) // self.LINE_H)

    def _visible(self):
        """尾部优先：默认贴最新那一行；翻上去就往后挪窗口。"""
        cap = self._capacity()
        room = max(0, len(self._lines) - cap)
        self._offset = max(0, min(self._offset, room))
        self._overflow = self._offset
        end = len(self._lines) - self._offset
        return self._lines[max(0, end - cap) : end]

    def wheelEvent(self, event):
        """滚轮往上翻看更早的行；翻到头就停住。"""
        if not self._lines:
            return
        steps = event.angleDelta().y() / 120.0
        if not steps:
            return
        cap = self._capacity()
        room = max(0, len(self._lines) - cap)
        self._offset = int(max(0, min(room, self._offset + steps * 3)))
        self._t = 1.0
        self.update()
        event.accept()

    # ---------------- 动画 ----------------
    def _stop(self):
        if self._anim is not None:
            self._anim.stop()
            self._anim = None

    def _animate(self):
        self._stop()
        count = len(self._visible())
        if count <= 0:
            self._t = 1.0
            self.update()
            return
        total = min(
            self.TOTAL_MS, self.LINE_MS + max(0, count - 1) * self.STAGGER_MS
        )
        self._span = min(1.0, self.LINE_MS / total)
        gap = 0.0 if count < 2 else min(1.0, self.STAGGER_MS / total)
        self._step = min(gap, max(0.0, (1.0 - self._span) / (count - 1)))
        self._t = 0.0
        self._anim = Motion(
            self, self._on_frame, total, QEasingCurve.Type.Linear, tick_ms=8
        ).start()

    def _on_frame(self, t):
        self._t = t
        self.update()

    def _line_progress(self, index):
        if self._span <= 0:
            return 1.0
        p = (self._t - index * self._step) / self._span
        return 0.0 if p < 0 else (1.0 if p > 1 else p)

    def resizeEvent(self, event):
        # 窗口一变高变矮，能放的行数就变了：把动画按新的行数重排一遍
        if self._lines and self._anim is None:
            self._animate()
        super().resizeEvent(event)

    # ---------------- 绘制 ----------------
    def paintEvent(self, event):
        lines = self._visible()
        if not lines:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        font = QFont(LOG_FAMILY, 9)
        painter.setFont(font)
        metrics = painter.fontMetrics()
        body_w = max(10.0, self.width() - self.STAMP_W - self.KIND_W - 2)
        for i, (stamp, body, kind) in enumerate(lines):
            p = self._line_progress(i)
            if p <= 0.001:
                continue
            y = 3 + i * self.LINE_H
            dx = -self.SLIDE * (1.0 - p)
            alpha = int(255 * (p ** 0.85))  # 前段透明、后段实，滑到位时正好满
            if stamp:
                painter.setPen(QColor(126, 139, 153, int(alpha * 0.72)))
                painter.drawText(
                    QRectF(dx, y, self.STAMP_W, self.LINE_H),
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                    stamp,
                )
            if kind:
                block = kind.split("/")[0]
                rgb = self.KIND_COLOR.get(block, (126, 139, 153))
                painter.setPen(QColor(rgb[0], rgb[1], rgb[2], int(alpha * 0.95)))
                painter.drawText(
                    QRectF(dx + self.STAMP_W, y, self.KIND_W, self.LINE_H),
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                    f"[{kind}]",
                )
            warm = kind.split("/")[0] in ("Error", "Warn") or any(
                k in body for k in ("失败", "错误", "Error", "Traceback", "警告")
            )
            color = (240, 179, 107) if warm else (222, 232, 240)
            painter.setPen(QColor(color[0], color[1], color[2], int(alpha * 0.9)))
            # 没时间戳也没类型的（分隔线、说明句）从最左边起排，别留两道空栏
            bx = dx + (self.STAMP_W + self.KIND_W if (stamp or kind) else 0)
            painter.drawText(
                QRectF(bx, y, body_w + (self.KIND_W if not (stamp or kind) else 0), self.LINE_H),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                metrics.elidedText(body, Qt.TextElideMode.ElideRight, int(body_w)),
            )


class UpdatePage(BasePage):
    """更新与传递优化：先挂一个「查看日志」，点开把日志一条条滑出来。

    点按钮的动效跟切选项卡一个路子——整页先淡着往右让开，再带着新内容
    从下面飘回来；回来的时候日志是逐行从左滑入的，读完最后一行正好停住。
    """

    def __init__(self, parent, cfg, on_change):
        super().__init__(parent, "更新与传递优化")
        self._cfg = cfg
        self._on_change = on_change
        self._busy = False
        self._source = ""  # 下面摆的是哪几个日志文件

        self._btn = QPushButton(T("查看日志"), self)
        self._btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn.setFont(QFont(TEXT_FAMILY, 9))
        self._btn.setStyleSheet(
            "QPushButton{background:rgba(255,255,255,14);border:1px solid rgba(255,255,255,28);"
            "border-radius:8px;color:#DEE8F0;padding:4px 10px;}"
            "QPushButton:hover{background:rgba(255,255,255,26);border:1px solid rgba(74,227,138,140);}"
            "QPushButton:pressed{background:rgba(74,227,138,60);}"
        )
        self._btn.clicked.connect(self._peek_logs)
        self._movers["peek"] = (self._btn, 0, 0, 108, 32)

        self._stream = LogStream(self)
        self._movers["stream"] = (self._stream, 0, 0, 0, 0)
        self._on = None  # 调试日志开没开；没开就不给按钮，只留一句去哪开
        self._sync_gate()
        self._relayout()

    def _sync_gate(self):
        """按钮跟着「调试日志」走：关着就没得看，别给一个点了没反应的入口。"""
        on = bool(self._cfg.get("debug log", False))
        if on == self._on:
            return
        self._on = on
        self._btn.setVisible(on)

    def apply_language(self):
        """按钮上的死字重设一遍，其余靠重画。"""
        self._btn.setText(T("查看日志"))
        self.update()

    def fade_in(self):
        self._sync_gate()  # 可能刚从高级页把开关拨了
        super().fade_in()

    # ---------------- 取日志 ----------------
    def _read_logs(self):
        """两个进程各写一份，按主程序在前、设置窗在后拼起来，都算「全部日志」。"""
        mod = logbook_module()
        if mod is None:
            return ["日志模块没能装上，先看看控制台里的报错。"], ""
        lines = []
        names = []
        for prefix in ("AuroraEcho", "Settings"):
            path = Path(mod.log_path(prefix))
            if not path.exists():
                continue
            part = mod.tail(path, 1200)
            if not part:
                continue
            if lines:
                lines.append("")
            lines.append(f"──── {path.name} ────")
            lines.extend(part)
            names.append(path.name)
        if not lines:
            return (
                [
                    "还没有日志。",
                    "去「高级操作」把「调试日志」打开，再启动一次 AuroraEcho，",
                    "这里就会一行一行摆出它的运行记录。",
                ],
                "",
            )
        return lines, " · ".join(names)

    def _peek_logs(self):
        print("[LOG] 点开查看日志")
        if self._busy:
            return
        self._busy = True
        self.fade_out()  # 跟切页一样：先让开，再带着内容回来
        QTimer.singleShot(PAGE_OUT_MS, self._fill)

    def _fill(self):
        print("[LOG] 日志读取完成")
        lines, source = self._read_logs()
        self._source = source
        self._stream.set_lines(lines)
        self._busy = False
        self.fade_in()

    # ---------------- 布局 ----------------
    def _stream_top(self):
        return ROW_TOP + 62

    def _relayout(self):
        width = self._content_width()
        self._movers["peek"] = (self._btn, PAGE_PAD + width - 108, ROW_TOP - 2, 108, 32)
        self._movers["stream"] = (
            self._stream,
            PAGE_PAD,
            self._stream_top(),
            width,
            max(60, self.height() - self._stream_top() - 46),
        )
        super()._relayout()

    # ---------------- 绘制 ----------------
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        self._begin_paint(painter)
        self._paint_title(painter)

        label_font = QFont(TEXT_FAMILY, ROW_LABEL_PT)
        desc_font = QFont(TEXT_FAMILY, ROW_DESC_PT)
        width = self._content_width() - 128

        painter.setFont(label_font)
        painter.setPen(QColor(ROW_LABEL_COLOR))
        painter.drawText(
            QRectF(PAGE_PAD, ROW_TOP, width, 22),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            T("运行日志"),
        )
        painter.setFont(desc_font)
        painter.setPen(QColor(ROW_DESC_COLOR))
        painter.drawText(
            QRectF(PAGE_PAD, ROW_TOP + 24, width, 20),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            T("把每次运行的输出摆在这")
            if self._on
            else T("调试日志还关着：去「高级操作」把它打开，这里才会摆出日志"),
        )

        foot = QRectF(PAGE_PAD, self.height() - 34, self._content_width(), 20)
        painter.setFont(QFont(TEXT_FAMILY, 8))
        painter.setPen(QColor(126, 139, 153, 170))
        total = len(self._stream._lines)
        cap = self._stream._capacity()
        if not self._on:
            tail = ""
        elif self._source:
            tail = T("{} · 共 {} 行").format(self._source, total)
            if total > cap:
                if self._stream._offset:
                    tail += T(" · 往上看 {} 行，滚轮往下回到最新").format(
                        self._stream._offset
                    )
                else:
                    tail += T(" · 摆得下 {} 行，滚轮往上看更早的").format(cap)
        else:
            tail = T("点右上角「查看日志」把它摆出来")
        painter.drawText(
            foot,
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            painter.fontMetrics().elidedText(
                tail, Qt.TextElideMode.ElideRight, int(foot.width())
            ),
        )


class SettingsWindow(QWidget):
    def __init__(self):
        print("[SETTINGS] 开始搭设置窗")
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
            4: AdvancedPage(self, self._cfg, self._apply_setting, window=self),
            5: WakePage(self, self._cfg, self._apply_setting),
            6: AppearancePage(self, self._cfg, self._apply_setting, window=self),
            8: UpdatePage(self, self._cfg, self._apply_setting),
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
        print(f"[SETTINGS] 修改设置 {key} = {value!r}")
        if key == "auto start":
            set_auto_start(value)

    def apply_language(self):
        """语言一换：所有页面重画一遍，控件上的死字也重设一遍。

        页面上的文字都是 paintEvent 里现画的，update() 一下就是新语言；
        真正的控件（按钮、下拉、输入框）得单独再叫一次。
        """
        self._nav.update()
        for page in self._pages.values():
            page.update()
            refresh = getattr(page, "apply_language", None)
            if callable(refresh):
                refresh()
        self._buttons.update()
        mod = i18n_module()
        lang = mod.language() if mod is not None else "中文"
        print(f"[UI] 语言切换为 {lang}，整窗重画")

    def _switch_page(self, index):
        """切页：旧页往右让开，新页隔一小会儿从下方飘上来，接得上看不断。"""
        print(f"[UI] 切换页面 {index}")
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
        print("[ANIM] 设置窗开场")
        self.show()
        self.raise_()
        self.activateWindow()

        # 1) 点弹出来
        self._animate(b"dotScale", 1.0, APPEAR_MS, QEasingCurve.Type.OutCubic)
        # 2) 停住，再收回
        QTimer.singleShot(APPEAR_MS + HOLD_MS, self._retract)

    def _retract(self):
        print("[ANIM] 圆点收回")
        if not self.isVisible():
            return
        self._animate(
            b"dotScale", 0.0, RETRACT_MS, QEasingCurve.Type.InCubic, self._expand_to_full
        )

    def _expand_to_full(self):
        """点收没了，窗口从这个位置长满整块屏幕。"""
        print("[ANIM] 扩张成全屏")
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
        print("[ANIM] 条目滑进画面")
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
        print("[UI] 关闭设置窗")
        self._fade_then(self.close, CLOSE_FADE_MS)

    def closeEvent(self, event):
        """关窗收尾：后台线程先安顿好再让窗口走。

        不加这一步，探测/下载线程会跟着页面一起被 Qt 销毁，
        控制台就冒出那句 "QThread: Destroyed while thread is still running"。
        """
        print("[UI] 设置窗收尾退出")
        for page in self._pages.values():
            stop = getattr(page, "shutdown", None)
            if stop is None:
                continue
            try:
                stop()
            except Exception as exc:
                print("[线程] 收尾失败：", exc)
        super().closeEvent(event)

    def _fade_minimize(self):
        """最小化：一样先淡掉，躺下之后再把自己复位成不透明，唤回来才看得见。"""
        print("[UI] 最小化设置窗")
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


# 高级页里改过的常量在这里覆盖回来（只影响运行期，源码不动）
try:
    sys.path.insert(0, str(Path(__file__).resolve().parent))  # 从别处启动也能找到 params.py
    import params as _params

    _params.apply(globals())
except Exception as _exc:  # 没这个文件、配置坏了，都不该拦住设置窗
    print("[参数] 覆盖跳过：", _exc)


def main():
    # 调试日志关着就只打在控制台；开了才落进 logs/Settings-日期.log
    try:
        logbook_module().setup("Settings")
    except Exception as exc:
        print("[日志] 初始化失败：", exc)

    app = QApplication(sys.argv)
    window = SettingsWindow()
    window.play_intro()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()

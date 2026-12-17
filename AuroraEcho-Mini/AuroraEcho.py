"""AuroraEcho Mini —— 只留 AI 的那一档，超小版。

喊一声「你好极光」或者按一下快捷键，弹出一个很小的小条，说句话，它答。

没有启动画面、没有加载动画、没有任何窗口背景——两个窗口都是无边框透明底，
只有控件自己那一点点底色。启动是静默的，要是不想第一步看见设置窗，
在设置里勾上「启动时不显示窗口」，它就安静蹲在托盘里等唤醒。

    python AuroraEcho.py

依赖：PyQt6、numpy、sounddevice、sherpa-onnx。
语音模型优先用自己 assets/models 下那份，没有就只读借用标准版那份。
"""

import ctypes
import json
import lzma
import math
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from PyQt6.QtCore import QObject, Qt, QThread, pyqtSignal
from PyQt6.QtGui import QAction, QColor, QIcon, QKeySequence, QPainter, QPixmap
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QKeySequenceEdit,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

HERE = Path(__file__).resolve().parent
CONFIG = HERE / "config" / "mini.json"
MODEL_NAME = "sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17"
MODEL_BYTES = 239233841
RATE, BLOCK, THREADS = 16000, 3200, 2
SILENCE_BLOCKS, MIN_SPEECH, MAX_BLOCKS, PREROLL = 9, 3, 90, 10
GATE, MIN_RMS = 0.34, 60

ACCENT = "#4ae38a"  # 绿，一直这个色
TEXT, DIM = "#e6e9ec", "#8f9aa6"
FILL, EDGE = "rgba(12,15,18,205)", "rgba(110,170,140,120)"

STYLE = f"""
* {{ color: {TEXT}; font-family: 'Microsoft YaHei'; font-size: 13px; }}
QWidget {{ background: transparent; }}
QLineEdit, QComboBox, QKeySequenceEdit {{
    background: {FILL}; border: 1px solid {EDGE}; border-radius: 7px;
    padding: 6px 9px; selection-background-color: {ACCENT}; selection-color: #08120c;
}}
QLineEdit:focus, QComboBox:focus, QKeySequenceEdit:focus {{ border-color: {ACCENT}; }}
QLineEdit::placeholder {{ color: #6f7a86; }}
QComboBox QAbstractItemView {{
    background: #14171a; border: 1px solid {EDGE}; selection-background-color: #1f2a24;
}}
QPushButton {{
    background: {ACCENT}; border: 0; border-radius: 7px; padding: 6px 16px;
    color: #08120c; font-weight: 600;
}}
QPushButton#ghost {{ background: {FILL}; color: {TEXT}; font-weight: 400; border: 1px solid {EDGE}; }}
QPushButton#close {{ background: transparent; border: 0; color: {DIM}; font-size: 15px; padding: 0 6px; }}
QPushButton#close:hover {{ color: #ff6b6b; }}
QLabel {{ background: transparent; }}
QLabel#dim {{ color: {DIM}; font-size: 12px; }}
QCheckBox {{ background: transparent; padding: 2px 0; }}
QCheckBox::indicator {{
    width: 15px; height: 15px; border-radius: 4px;
    border: 1px solid {EDGE}; background: {FILL};
}}
QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; }}
"""

DEFAULTS = {
    "wake word": "你好极光",
    "hotkey": "Ctrl+Alt+Space",
    "provider": "ollama",
    "model": "qwen3:8b",
    "base url": "http://127.0.0.1:11434",
    "api key": "",
    "system": "你是 AuroraEcho，说话像人，简短、直接、有温度。",
    "autostart": False,
    "start hidden": False,
}

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
APP_KEY = "AuroraEchoMini"


def log(tag, text):
    print(f"[{time.strftime('%H:%M:%S')}] [{tag}] {text}", flush=True)


def load():
    cfg = dict(DEFAULTS)
    try:
        cfg.update(json.loads(CONFIG.read_text(encoding="utf-8")))
    except FileNotFoundError:
        save(cfg)
    except Exception as exc:
        log("Config/ERR", f"read failed: {exc}")
    return cfg


def save(cfg):
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    CONFIG.write_text(json.dumps(cfg, ensure_ascii=False, indent=4), encoding="utf-8")
    log("Config/ED", f"saved to {CONFIG}")


# ---------------------------------------------------------------- 开机自启
def startup_command():
    """照着现在这个跑法原样再来一遍，不去找别的解释器。

    开发时：sys.argv[0] 拿本文件路径，配现在这个 python，一起写进注册表；
    打包后（sys.frozen）：本体就是 sys.executable，直接起它自己。
    这样两边的路径都是运行时的真路径，PyInstaller 打包也不会报错。
    """
    runner = Path(sys.executable).resolve()
    if getattr(sys, "frozen", False):
        return f'"{runner}"'
    script = Path(sys.argv[0]).resolve() if sys.argv and sys.argv[0] else HERE / "AuroraEcho.py"
    return f'"{runner}" "{script}"'


def set_autostart(on):
    if sys.platform != "win32":
        return False
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_ALL_ACCESS) as key:
            if on:
                winreg.SetValueEx(key, APP_KEY, 0, winreg.REG_SZ, startup_command())
                log("Auto/ED", f"autostart on: {startup_command()}")
            else:
                try:
                    winreg.DeleteValue(key, APP_KEY)
                    log("Auto/ED", "autostart off")
                except FileNotFoundError:
                    log("Auto/ED", "autostart already off")
    except Exception as exc:
        log("Auto/ERR", f"registry failed: {exc}")
        return False
    return True


# ---------------------------------------------------------------- 语音：听
def model_dir():
    """先找自己那份，没有再借标准版那份（只借不复制，省一份 228MB）。"""
    for base in (HERE / "assets" / "models", HERE.parent / "AuroraEcho-Standard" / "assets" / "models"):
        path = base / MODEL_NAME
        if (path / "model.int8.onnx").exists() or list(path.glob("*.xz.0*")):
            return path
    return None


class _Chain:
    """把几卷分卷读成一个连续文件流。"""

    def __init__(self, paths):
        self._paths, self._i, self._fh = list(paths), -1, None
        self._next()

    def _next(self):
        if self._fh:
            self._fh.close()
        self._i += 1
        self._fh = open(self._paths[self._i], "rb") if self._i < len(self._paths) else None

    def read(self, size):
        while self._fh:
            got = self._fh.read(size)
            if got:
                return got
            self._next()
        return b""

    def close(self):
        if self._fh:
            self._fh.close()


def ensure_model(folder):
    """仓库里放的是 xz 分卷，第一次跑在这里拼回去；之后直接命中 onnx。"""
    onnx = folder / "model.int8.onnx"
    if onnx.exists() and onnx.stat().st_size == MODEL_BYTES:
        return onnx
    parts = sorted(folder.glob("model.int8.onnx.xz.*"))
    if not parts:
        raise FileNotFoundError(f"没有模型也没有分卷：{folder}")
    log("Voice/ING", f"unpacking model from {len(parts)} parts")
    temp = onnx.with_suffix(".onnx.part")
    with lzma.open(_Chain(parts), "rb") as src, temp.open("wb") as out:
        while True:
            block = src.read(4 * 1024 * 1024)
            if not block:
                break
            out.write(block)
    os.replace(temp, onnx)
    log("Voice/ED", f"model unpacked, {onnx.stat().st_size} bytes")
    return onnx


def normalize(text):
    return "".join(ch for ch in str(text) if ch not in " ,，。、！？!?" and not ch.isspace())


class Ear:
    """一条线程：开麦 → 靠音量判端点 → 一句话解一次 → 回调。"""

    def __init__(self, on_woke, on_heard, on_state):
        self.on_woke, self.on_heard, self.on_state = on_woke, on_heard, on_state
        self._stop, self._awake, self._key = threading.Event(), False, load()["wake word"]

    def start(self):
        threading.Thread(target=self._run, name="MiniEar", daemon=True).start()

    def stop(self):
        self._stop.set()

    def expect(self):
        """按了快捷键：下一句直接当问题。"""
        self._awake = True

    def _run(self):
        log("Voice/ING", "loading voice model")
        try:
            import numpy as np
            import sherpa_onnx
        except Exception as exc:
            self.on_state(f"缺少语音依赖：{exc}")
            log("Voice/ERR", f"missing dependency: {exc}")
            return
        try:
            import sounddevice as sd
        except Exception as exc:
            self.on_state(f"缺少麦克风依赖：{exc}")
            log("Voice/ERR", f"missing sounddevice: {exc}")
            return

        folder = model_dir()
        if folder is None:
            self.on_state("找不到语音模型")
            log("Voice/ERR", "model folder missing")
            return
        try:
            onnx = ensure_model(folder)
            recognizer = sherpa_onnx.OfflineRecognizer.from_sense_voice(
                model=str(onnx), tokens=str(folder / "tokens.txt"),
                num_threads=THREADS, use_itn=True, language="zh", debug=False,
            )
            stream = sd.RawInputStream(samplerate=RATE, blocksize=BLOCK, dtype="int16", channels=1)
            stream.start()
        except Exception as exc:
            self.on_state(f"语音起不来：{exc}")
            log("Voice/ERR", f"start failed: {exc}")
            return

        log("Voice/ED", f"listening for 「{self._key}」")
        self.on_state("就绪")
        pre, take, quiet, speaking = [], [], 0, False
        try:
            while not self._stop.is_set():
                data, _ = stream.read(BLOCK)
                raw = bytes(data)
                loud = self._level(raw) > GATE
                if not speaking:
                    pre.append(raw)
                    if len(pre) > PREROLL:
                        pre.pop(0)
                    if loud:
                        speaking, quiet, take, pre = True, 0, list(pre), []
                    continue
                take.append(raw)
                quiet = quiet + 1 if not loud else 0
                if quiet < SILENCE_BLOCKS and len(take) < MAX_BLOCKS:
                    continue
                speaking, quiet = False, 0
                if len(take) >= MIN_SPEECH:
                    text = self._decode(np, recognizer, b"".join(take))
                    if text:
                        log("Voice/ED", f"heard: {text}")
                        self._handle(text)
                take = []
        except Exception as exc:
            log("Voice/ERR", f"loop broke: {exc}")
            self.on_state(f"监听中断：{exc}")
        finally:
            try:
                stream.stop()
                stream.close()
            except Exception:
                pass

    def _decode(self, np, recognizer, raw):
        samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
        s = recognizer.create_stream()
        s.accept_waveform(RATE, samples)
        recognizer.decode_stream(s)
        return (s.result.text or "").strip()

    def _handle(self, text):
        self._key = load()["wake word"]
        key, clean = normalize(self._key), normalize(text)
        if key and key in clean:
            tail = clean.split(key, 1)[1]
            self._awake = False
            self.on_woke()
            if len(tail) >= 2:
                self.on_heard(tail)
            else:
                self._awake = True
                self.on_state("正在聆听")
            return
        if self._awake:
            self._awake = False
            self.on_heard(clean)

    @staticmethod
    def _level(raw):
        if not raw:
            return 0.0
        total, count = 0, len(raw) // 2
        for i in range(0, len(raw) - 1, 2):
            sample = raw[i] | (raw[i + 1] << 8)
            if sample >= 32768:
                sample -= 65536
            total += sample * sample
        rms = math.sqrt(total / max(1, count))
        return 0.0 if rms <= MIN_RMS else min(1.0, math.log10(rms / MIN_RMS) / 2.2)


# ---------------------------------------------------------------- AI：问
def ask(question):
    """本地 Ollama 和 OpenAI 格式的接口都走这条路，不额外装 SDK。"""
    cfg = load()
    messages = [{"role": "system", "content": cfg["system"]}, {"role": "user", "content": question}]
    base = cfg["base url"].rstrip("/")
    headers = {"Content-Type": "application/json"}
    if cfg["provider"] == "api":
        url = f"{base}/chat/completions"
        if cfg["api key"]:
            headers["Authorization"] = f"Bearer {cfg['api key']}"
    else:
        url = f"{base}/api/chat"
    body = json.dumps({"model": cfg["model"], "messages": messages, "stream": False}).encode()
    log("AI/ING", f"{cfg['provider']} {cfg['model']} <- {question[:30]}")
    started = time.time()
    req = urllib.request.Request(url, data=body, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=180) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:300]
        log("AI/ERR", f"http {exc.code}: {detail}")
        return f"接口报错 {exc.code}：{detail}"
    except Exception as exc:
        log("AI/ERR", f"{type(exc).__name__}: {exc}")
        return f"连不上模型：{exc}"
    if cfg["provider"] == "api":
        text = (data.get("choices") or [{}])[0].get("message", {}).get("content", "")
    else:
        text = data.get("message", {}).get("content", "")
    log("AI/ED", f"answered in {time.time() - started:.1f}s")
    return (text or "（模型没给内容）").strip()


class Worker(QThread):
    done = pyqtSignal(str)

    def __init__(self, question, parent=None):
        super().__init__(parent)
        self._q = question

    def run(self):
        try:
            self.done.emit(ask(self._q))
        except Exception as exc:  # 引擎炸了也别把窗口带下去
            self.done.emit(f"出错了：{exc}")


# ---------------------------------------------------------------- 快捷键
MODS = {"ctrl": 0x2, "alt": 0x1, "shift": 0x4, "win": 0x8}
MOD_NOREPEAT, WM_HOTKEY, WM_QUIT = 0x4000, 0x0312, 0x0012


def parse_hotkey(spec):
    parts = [p.strip().lower() for p in str(spec).split("+") if p.strip()]
    if not parts:
        return None
    mods = 0
    for part in parts[:-1]:
        if part not in MODS:
            return None
        mods |= MODS[part]
    key = parts[-1].upper()
    if len(key) == 1 and key.isalnum():
        vk = ord(key)
    elif key.startswith("F") and key[1:].isdigit() and 1 <= int(key[1:]) <= 12:
        vk = 0x70 + int(key[1:]) - 1
    else:
        vk = {"SPACE": 0x20, "TAB": 0x09, "ENTER": 0x0D, "ESC": 0x1B}.get(key)
    return None if vk is None else (mods | MOD_NOREPEAT, vk)


class Hotkey(QThread):
    """RegisterHotKey 绑线程，消息循环也得在这条线程里跑。"""

    fired = pyqtSignal()

    def __init__(self, spec, parent=None):
        super().__init__(parent)
        self._spec, self._tid, self._stopping = spec, 0, False

    def run(self):
        parsed = parse_hotkey(self._spec)
        if sys.platform != "win32" or not parsed:
            log("Key/ERR", f"bad or unsupported hotkey: {self._spec}")
            return
        from ctypes import wintypes

        mods, vk = parsed
        user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
        probe = wintypes.MSG()
        user32.PeekMessageW(ctypes.byref(probe), None, 0, 0, 0)  # 先把消息队列建出来
        self._tid = kernel32.GetCurrentThreadId()
        if self._stopping:
            return
        if not user32.RegisterHotKey(None, 1, mods, vk):
            log("Key/ERR", f"register failed: {self._spec} 可能被别的程序占了")
            return
        log("Key/ED", f"hotkey on: {self._spec}")
        msg = wintypes.MSG()
        try:
            while not self._stopping and user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == WM_HOTKEY:
                    self.fired.emit()
        finally:
            user32.UnregisterHotKey(None, 1)

    def stop(self):
        self._stopping = True
        if self._tid:
            ctypes.windll.user32.PostThreadMessageW(self._tid, WM_QUIT, 0, 0)


# ---------------------------------------------------------------- 两个窗口的底子
class Frame(QWidget):
    """无边框、无窗口背景，按住任意空白处就能拖走；任务栏里照样有一格。"""

    def __init__(self, title):
        super().__init__()
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setWindowTitle(title)
        self.setStyleSheet(STYLE)
        self._grip = None

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._grip = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if self._grip is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._grip)
            event.accept()

    def mouseReleaseEvent(self, event):
        self._grip = None


def close_button(tip):
    btn = QPushButton("✕")
    btn.setObjectName("close")
    btn.setToolTip(tip)
    return btn


# ---------------------------------------------------------------- 很小的问答条
class Ask(Frame):
    """一条小窄条：上面输入框，中间临时贴答案，下面是状态。没有底色、没有动画。"""

    submitted = pyqtSignal(str)

    def __init__(self):
        super().__init__("AuroraEcho Mini")
        self.setFixedWidth(420)
        self.input = QLineEdit()
        self.input.setPlaceholderText("不方便说话就打字，回车发送")
        self.input.returnPressed.connect(self._on_send)

        self.answer = QLabel()
        self.answer.setWordWrap(True)
        self.answer.setVisible(False)

        self.status = QLabel("就绪")
        self.status.setObjectName("dim")

        top = QHBoxLayout()
        top.setSpacing(6)
        top.addWidget(self.input, 1)
        top.addWidget(close_button("收起"))

        foot = QHBoxLayout()
        foot.addWidget(self.status)
        foot.addStretch(1)

        box = QVBoxLayout(self)
        box.setContentsMargins(14, 12, 10, 10)
        box.setSpacing(6)
        box.addLayout(top)
        box.addWidget(self.answer)
        box.addLayout(foot)  # 状态贴着底边

        self.input.setFocus()
        self._worker = None
        self._fit()

    def _fit(self):
        self.adjustSize()

    def set_status(self, text):
        self.status.setText(text)

    def _on_send(self):
        text = self.input.text().strip()
        if text:
            self.input.clear()
            self.submitted.emit(text)

    def ask(self, question, from_voice=False):
        if self._worker and self._worker.isRunning():
            self.set_status("上一句还在答")
            return
        self.show()
        self.raise_()
        self.input.setFocus()
        if not from_voice:
            self.input.setText(question)
        self.answer.setVisible(True)
        self.answer.setText(f"你：{question}")
        self.answer.setStyleSheet(f"color:{DIM};")
        self._fit()
        self.set_status("正在思考")
        log("Ask/ING", f"{question[:40]}")
        self._worker = Worker(question, self)
        self._worker.done.connect(lambda text, q=question: self._on_answer(q, text))
        self._worker.start()

    def _on_answer(self, question, text):
        self.answer.setVisible(True)
        self.answer.setText(text)
        self.answer.setStyleSheet(f"color:{TEXT};")
        self._fit()
        self.set_status("就绪")

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.hide()
        else:
            super().keyPressEvent(event)

    def hideEvent(self, event):
        self.answer.setVisible(False)
        self.answer.clear()
        self._fit()
        super().hideEvent(event)


# ---------------------------------------------------------------- 设置窗本身
class Settings(Frame):
    """启动先看见这个；没有动画，静默出来。关掉它 = 退出程序。"""

    saved = pyqtSignal(dict)
    quit_asked = pyqtSignal()

    def __init__(self):
        super().__init__("AuroraEcho Mini · 设置")
        cfg = load()
        self.setFixedWidth(560)

        head = QHBoxLayout()
        title = QLabel("AuroraEcho Mini")
        title.setStyleSheet(f"font-size:15px;font-weight:600;color:{ACCENT};")
        head.addWidget(title)
        head.addStretch(1)
        shut = close_button("退出程序")
        shut.clicked.connect(self.quit_asked.emit)
        head.addWidget(shut)

        self.provider = QComboBox()
        self.provider.addItems(["ollama", "api"])
        self.provider.setCurrentText(cfg["provider"])
        self.model = QLineEdit(cfg["model"])
        self.base = QLineEdit(cfg["base url"])
        self.key = QLineEdit(cfg["api key"])
        self.key.setEchoMode(QLineEdit.EchoMode.Password)
        self.key.setPlaceholderText("走云端接口才要填")
        self.hotkey = QKeySequenceEdit(QKeySequence(cfg["hotkey"]))
        self.hotkey.setMaximumSequenceLength(1)
        self.wake = QLineEdit(cfg["wake word"])

        form = QGridLayout()
        form.setHorizontalSpacing(10)
        form.setVerticalSpacing(8)
        rows = [
            ("引擎", self.provider, "模型", self.model),
            ("接口地址", self.base, "API Key", self.key),
            ("快捷键", self.hotkey, "唤醒词", self.wake),
        ]
        for i, (l1, w1, l2, w2) in enumerate(rows):
            form.addWidget(QLabel(l1), i * 2, 0)
            form.addWidget(QLabel(l2), i * 2, 2)
            form.addWidget(w1, i * 2 + 1, 0)
            form.addWidget(w2, i * 2 + 1, 2)
        form.setColumnStretch(0, 1)
        form.setColumnStretch(2, 1)

        self.auto = QCheckBox("开机自启")
        self.auto.setChecked(bool(cfg["autostart"]))
        self.hidden = QCheckBox("启动时不显示窗口")
        self.hidden.setChecked(bool(cfg["start hidden"]))
        toggles = QHBoxLayout()
        toggles.addWidget(self.auto)
        toggles.addSpacing(18)
        toggles.addWidget(self.hidden)
        toggles.addStretch(1)

        self.store_btn = QPushButton("保存")
        self.store_btn.clicked.connect(self.store)
        self.tray_btn = QPushButton("收进托盘")
        self.tray_btn.setObjectName("ghost")
        self.tray_btn.clicked.connect(self.hide)
        self.tip = QLabel("")
        self.tip.setObjectName("dim")

        acts = QHBoxLayout()
        acts.addWidget(self.store_btn)
        acts.addWidget(self.tray_btn)
        acts.addWidget(self.tip)
        acts.addStretch(1)

        box = QVBoxLayout(self)
        box.setContentsMargins(18, 14, 14, 14)
        box.setSpacing(10)
        box.addLayout(head)
        box.addLayout(form)
        box.addLayout(toggles)
        box.addLayout(acts)
        self.adjustSize()

    def values(self):
        cfg = load()
        cfg["provider"] = self.provider.currentText()
        cfg["model"] = self.model.text().strip()
        cfg["base url"] = self.base.text().strip()
        cfg["api key"] = self.key.text().strip()
        cfg["hotkey"] = self.hotkey.keySequence().toString() or "Ctrl+Alt+Space"
        cfg["wake word"] = self.wake.text().strip() or "你好极光"
        cfg["autostart"] = self.auto.isChecked()
        cfg["start hidden"] = self.hidden.isChecked()
        return cfg

    def store(self):
        cfg = self.values()
        save(cfg)
        set_autostart(cfg["autostart"])
        self.tip.setText("已保存，立刻生效")
        self.saved.emit(cfg)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.hide()
        else:
            super().keyPressEvent(event)


def tray_icon():
    """没有图标文件，就画一个实心绿点，省一个 png。"""
    pix = QPixmap(64, 64)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
    painter.setBrush(QColor(ACCENT))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawEllipse(6, 6, 52, 52)
    painter.end()
    return QIcon(pix)


class App(QObject):
    def __init__(self, qapp):
        super().__init__()
        self.qapp = qapp
        self.ask_win = Ask()
        self.settings = Settings()
        self.ask_win.submitted.connect(self.ask_win.ask)
        self.settings.saved.connect(self.apply)
        self.settings.quit_asked.connect(self.quit)
        self.ear = Ear(self._on_woke, self._on_heard, self.ask_win.set_status)
        self.hotkey = None
        self.tray = self._tray()

    def _tray(self):
        tray = QSystemTrayIcon(tray_icon(), self)
        menu = QMenu()
        menu.addAction(QAction("问答", menu, triggered=self._on_hotkey))
        menu.addAction(QAction("设置", menu, triggered=self.show_settings))
        menu.addSeparator()
        menu.addAction(QAction("退出", menu, triggered=self.quit))
        tray.setContextMenu(menu)
        tray.setToolTip("AuroraEcho Mini")
        tray.activated.connect(
            lambda why: self._on_hotkey() if why == QSystemTrayIcon.ActivationReason.Trigger else None
        )
        tray.show()
        return tray

    def start(self):
        cfg = load()
        # 静默启动：没有加载窗、没有动画，日志也不弹东西
        log("Boot/ING", f"silent start, model {cfg['model']}")
        self.ear.start()
        self.bind_hotkey(cfg["hotkey"])
        log("Boot/ED", "tray ready")
        if not cfg["start hidden"]:
            self.show_settings()

    def show_settings(self):
        self.settings.show()
        self.settings.raise_()
        self.settings.activateWindow()

    def apply(self, cfg):
        """保存后立刻生效：换快捷键、换唤醒词，都不用重启。"""
        self.ear._key = cfg["wake word"]
        self.bind_hotkey(cfg["hotkey"])
        log("Config/ED", f"applied: model {cfg['model']}, hotkey {cfg['hotkey']}, wake {cfg['wake word']}")

    def bind_hotkey(self, spec):
        if self.hotkey:
            self.hotkey.stop()
        self.hotkey = Hotkey(spec, self)
        self.hotkey.fired.connect(self._on_hotkey)
        self.hotkey.start()

    def _on_hotkey(self):
        log("Key/ED", "hotkey fired")
        self.ask_win.show()
        self.ask_win.raise_()
        self.ask_win.activateWindow()
        self.ask_win.input.setFocus()
        self.ear.expect()
        self.ask_win.set_status("正在聆听")

    def _on_woke(self):
        self.ask_win.show()
        self.ask_win.raise_()
        self.ask_win.activateWindow()
        self.ask_win.set_status("正在聆听")

    def _on_heard(self, text):
        self.ask_win.ask(text, from_voice=True)

    def quit(self):
        log("Boot/ING", "quitting")
        self.ear.stop()
        if self.hotkey:
            self.hotkey.stop()
        self.qapp.quit()


def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    shell = App(app)
    shell.start()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())

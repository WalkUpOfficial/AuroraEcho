"""Mini 的设置窗：四个格子，存完就关，没有动画也没有别的页。

    唤醒词 · 快捷键 · 引擎/模型 · 接口地址

改完写进 config/mini.json，主程序那边隔两秒自己重读。
"""

import json
import sys
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QKeySequence
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QGridLayout,
    QLabel,
    QKeySequenceEdit,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

HERE = Path(__file__).resolve().parent
CONFIG = HERE / "config" / "mini.json"
DEFAULTS = {
    "wake word": "你好极光",
    "hotkey": "Ctrl+Alt+Space",
    "provider": "ollama",
    "model": "qwen3:8b",
    "base url": "http://127.0.0.1:11434",
    "api key": "",
    "system": "你是 AuroraEcho，说话像人，简短、直接、有温度。",
}


def load():
    cfg = dict(DEFAULTS)
    try:
        cfg.update(json.loads(CONFIG.read_text(encoding="utf-8")))
    except Exception:
        pass
    return cfg


class MiniSettings(QWidget):
    def __init__(self):
        super().__init__()
        self.cfg = load()
        self.setWindowTitle("AuroraEcho Mini 设置")
        self.setFixedSize(460, 260)
        self.setStyleSheet(
            "QWidget{background:#14171a;color:#e6e9ec;font-family:'Microsoft YaHei';font-size:13px;}"
            "QLineEdit,QComboBox,QKeySequenceEdit{background:#0e1114;border:1px solid #2a3036;"
            "border-radius:8px;padding:7px 10px;color:#e6e9ec;}"
            "QLabel{color:#9aa6b2;}"
            "QPushButton{background:#4ae38a;border:0;border-radius:8px;padding:8px 18px;color:#08120c;font-weight:600;}"
        )

        grid = QGridLayout()
        grid.setContentsMargins(22, 20, 22, 12)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(12)

        self.wake = QLineEdit(self.cfg["wake word"])
        self.hotkey = QKeySequenceEdit(QKeySequence(self.cfg["hotkey"]))
        self.provider = QComboBox()
        self.provider.addItems(["ollama", "api"])
        self.provider.setCurrentText(self.cfg["provider"])
        self.model = QLineEdit(self.cfg["model"])
        self.base = QLineEdit(self.cfg["base url"])
        self.key = QLineEdit(self.cfg["api key"])
        self.key.setPlaceholderText("走 OpenAI 格式的接口才要填")

        rows = [
            ("唤醒词", self.wake),
            ("快捷键", self.hotkey),
            ("引擎", self.provider),
            ("模型", self.model),
            ("接口地址", self.base),
            ("API Key", self.key),
        ]
        for i, (label, field) in enumerate(rows):
            grid.addWidget(QLabel(label), i, 0)
            grid.addWidget(field, i, 1)
        grid.setColumnStretch(1, 1)

        self.tip = QLabel("本地 Ollama 填 http://127.0.0.1:11434；接口模式填到 /v1 那一层")
        self.tip.setStyleSheet("color:#69737d;font-size:11px;")
        save = QPushButton("保存")
        save.clicked.connect(self.store)

        box = QVBoxLayout(self)
        box.addLayout(grid)
        box.addWidget(self.tip)
        box.addStretch(1)
        box.addWidget(save, alignment=Qt.AlignmentFlag.AlignRight)

    def store(self):
        cfg = load()
        cfg["wake word"] = self.wake.text().strip() or "你好极光"
        cfg["hotkey"] = self.hotkey.keySequence().toString() or "Ctrl+Alt+Space"
        cfg["provider"] = self.provider.currentText()
        cfg["model"] = self.model.text().strip()
        cfg["base url"] = self.base.text().strip()
        cfg["api key"] = self.key.text().strip()
        CONFIG.parent.mkdir(parents=True, exist_ok=True)
        CONFIG.write_text(json.dumps(cfg, ensure_ascii=False, indent=4), encoding="utf-8")
        print(f"[{__import__('time').strftime('%H:%M:%S')}] [Settings/ED] saved", flush=True)
        self.close()


def main():
    app = QApplication(sys.argv)
    win = MiniSettings()
    win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())

"""截屏：把当前屏幕拍成一张 PNG，存进 assets/screenshots/。

为什么不用 Qt：引擎是独立进程，里面根本没有 QApplication，抓不到屏幕。
PIL 的 ImageGrab 走 Win32 的 BitBlt，副屏、负坐标都能一起拍进去。

拍完把路径记在 LAST_IMAGE 里。上层（Ollama 引擎 / agent-loop）要是配的模型
能看图，就把这张当附件塞给它；不能看就只留一张文件在磁盘上——绝不允许
模型凭空描述画面，那样比不截还糟。
"""

from pathlib import Path
import time

# ---------------- 可调常量：全部来自 config/params.json 的 tool-screen 节 ----------------
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[2]))
import conf as _conf
# ---- 以下是 config/params.json 的默认值；conf.apply 会用那里的真实内容覆盖
# 只给静态检查和「配置丢了」兜底，改数值请改 config/params.json。
ARGS = {'monitor': {'type': 'string', 'enum': ['all', 'main'], 'description': 'all=所有屏幕拼一张（默认）；main=只拍主屏'}, 'scale': {'type': 'integer', 'description': '缩放后的宽度上限，默认 1600；给 0 就保持原尺寸'}, 'name': {'type': 'string', 'description': '文件名前缀，可不填，默认 shot'}}
DESC = '把当前屏幕截图存成一张 PNG 文件。用户说“截个图”“看看屏幕上现在是什么”“把这一屏存下来”时用。它只负责拍下来，画面内容要由看图的模型自己看。'
NAME = 'get_screen'
PERM = 'perm screen'
REQUIRED = []
TITLE = '截屏'
SHOT_DIR = 'assets/screenshots'
MAX_WIDTH = 1600

_conf.apply(globals(), "tool-screen")

LAST_IMAGE = ""


def _out_dir():
    """截图目录放在项目自己的 assets 下，别丢系统临时目录里，用户找不到。"""
    folder = (Path(__file__).resolve().parents[2] / SHOT_DIR)
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _safe_name(name):
    """文件名里不能带路径分隔符和冒号，模型给什么都得先洗一遍。"""
    cleaned = "".join(ch for ch in str(name or "") if ch not in '\\/:*?"<>|').strip()
    return cleaned[:24] or "shot"


def run(monitor="all", scale=None, name=""):
    global LAST_IMAGE
    print(f"[SCREEN] 截屏，范围 {monitor}")
    try:
        from PIL import Image, ImageGrab
    except Exception as exc:
        print(f"[ERR] 没有 Pillow，截不了屏：{exc}")
        return f"（没装 Pillow，截不了屏：{exc}）"

    try:
        shot = ImageGrab.grab(all_screens=str(monitor or "all").lower() != "main")
    except Exception as exc:
        print(f"[ERR] 抓屏失败：{exc}")
        return f"（抓屏失败：{exc}）"

    raw_w, raw_h = shot.size
    limit = int(MAX_WIDTH if scale is None else scale or 0)
    if limit and raw_w > limit:
        shot = shot.resize((limit, round(raw_h * limit / raw_w)), Image.LANCZOS)
        print(f"[SCREEN] 缩到 {shot.size[0]}×{shot.size[1]}")
    else:
        print(f"[SCREEN] 原尺寸 {raw_w}×{raw_h}")

    path = _out_dir() / f"{_safe_name(name)}_{time.strftime('%Y%m%d_%H%M%S')}.png"
    try:
        shot.save(path, "PNG", optimize=True)
    except Exception as exc:
        print(f"[ERR] 存图失败：{exc}")
        return f"（存图失败：{exc}）"

    global LAST_IMAGE
    LAST_IMAGE = str(path)
    kb = path.stat().st_size / 1024
    print(f"[SCREEN] 存好 {path.name}，{shot.size[0]}×{shot.size[1]}，{kb:.0f} KB")
    shrink = f"，缩到 {shot.size[0]}×{shot.size[1]}" if shot.size[0] != raw_w else ""
    return f"已截屏：{raw_w}×{raw_h}{shrink}，{kb:.0f} KB，存在 {SHOT_DIR}/{path.name}"


def take_image():
    """上层取走这张图，只给一次；没有就返回空串。"""
    global LAST_IMAGE
    path, LAST_IMAGE = LAST_IMAGE, ""
    return path


if __name__ == "__main__":
    print(run())

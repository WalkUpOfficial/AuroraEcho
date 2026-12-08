"""日志：把屏幕上每一行 print 同时写进 logs/ 下的文件，带时间戳。

为什么这么做：出问题的时候只看控制台来不及——窗口一关字就没了，
那些「已注册」「解压失败」的现场全丢。这里把 stdout/stderr 换成一层
Tee：控制台照旧闪，同时一行一条追加进 logs/AuroraEcho-日期.log。

日志按天切，只保留最近 7 天，免得越攒越多。写法是行缓冲 + 每条 flush，
进程崩了也不会丢掉最后一行。
"""

import io
import sys
import threading
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]  # API-Engines -> 仓库根
LOG_DIR = ROOT / "logs"
KEEP_DAYS = 7

_lock = threading.Lock()
_fh = None
_installed = False


class _Null(io.TextIOBase):
    """pythonw 下没有控制台，sys.stdout 是 None；给它个哑对象，print 不至于炸。"""

    encoding = "utf-8"

    def write(self, text):
        return len(text) if text else 0

    def flush(self):
        return None


class _Tee(io.TextIOBase):
    """控制台一份、文件一份。文件那份按行加时间戳。"""

    encoding = "utf-8"

    def __init__(self, original, fh):
        self._orig = original or _Null()
        self._fh = fh
        self._buf = ""

    def write(self, text):
        if isinstance(text, bytes):
            text = text.decode("utf-8", "replace")
        try:
            self._orig.write(text)
        except Exception:
            pass
        if not text:
            return 0
        with _lock:
            self._buf += text
            while "\n" in self._buf:
                line, self._buf = self._buf.split("\n", 1)
                self._emit(line)
        return len(text)

    def _emit(self, line):
        stamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        try:
            self._fh.write(f"{stamp} {line}\n")
            self._fh.flush()
        except Exception:
            pass

    def flush(self):
        try:
            self._orig.flush()
        except Exception:
            pass
        with _lock:
            if self._buf:
                self._emit(self._buf)
                self._buf = ""
        try:
            self._fh.flush()
        except Exception:
            pass

    def writable(self):
        return True

    def isatty(self):
        return False


def _rotate(name):
    """只留最近 7 天的日志，同一天的接着往后写。"""
    limit = datetime.now() - timedelta(days=KEEP_DAYS)
    for old in LOG_DIR.glob(f"{name}-*.log"):
        try:
            day = datetime.strptime(old.stem.split("-", 1)[1], "%Y-%m-%d")
        except ValueError:
            continue
        if day < limit:
            try:
                old.unlink()
            except OSError:
                pass


def setup(name="AuroraEcho"):
    """装好日志，返回日志文件路径。重复调用只生效一次。"""
    global _fh, _installed
    if _installed:
        return _fh.name if _fh is not None else ""
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        _rotate(name)
        path = LOG_DIR / f"{name}-{datetime.now():%Y-%m-%d}.log"
        _fh = path.open("a", encoding="utf-8", buffering=1)
    except Exception as exc:  # 日志本身不该拦住程序启动
        print("[日志] 打不开日志文件：", exc)
        return ""

    sys.stdout = _Tee(sys.stdout, _fh)
    sys.stderr = _Tee(sys.stderr, _fh)
    _installed = True
    print(f"[日志] 写入 {path}")
    return str(path)


def log_path(name="AuroraEcho"):
    """当天日志的路径，没有就返回空串。"""
    return str(LOG_DIR / f"{name}-{datetime.now():%Y-%m-%d}.log") if LOG_DIR.exists() else ""
"""日志：把屏幕上每一行 print 同时写进 logs/ 下的文件，带时间戳。

为什么这么做：出问题的时候只看控制台来不及——窗口一关字就没了，
那些「已注册」「解压失败」的现场全丢。这里把 stdout/stderr 换成一层
Tee：控制台照旧闪，同时一行一条追加进 logs/AuroraEcho-日期.log。

但默认**不写文件**：要在设置 → 高级操作里把「调试日志」打开才落盘，
关着的时候 print 依旧打在控制台，行为跟以前一模一样。

日志按天切，只保留最近 7 天，免得越攒越多。写法是行缓冲 + 每条 flush，
进程崩了也不会丢掉最后一行。
"""

import io
import json
import sys
import threading
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]  # API-Engines -> 仓库根
LOG_DIR = ROOT / "logs"
CONFIG_PATH = ROOT / "config" / "startup" / "AuroraEcho.json"
KEEP_DAYS = 7

_lock = threading.Lock()
_fh = None
_installed = False
_orig_out = None
_orig_err = None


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


def enabled():
    """配置里「debug log」开没开。文件丢了、读坏了，一律当没开。"""
    try:
        cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except Exception:
        return False
    return bool(cfg.get("debug log", False))


def setup(name="AuroraEcho", force=None):
    """装好日志，返回日志文件路径；没开调试日志就返回空串、什么都不改。

    force=True 时无视配置直接装（测试用）。
    """
    global _fh, _installed, _orig_out, _orig_err
    if _installed:
        return _fh.name if _fh is not None else ""
    if not (enabled() if force is None else force):
        print("[日志] 调试日志关着，只写在控制台")
        return ""
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        _rotate(name)
        path = LOG_DIR / f"{name}-{datetime.now():%Y-%m-%d}.log"
        _fh = path.open("a", encoding="utf-8", buffering=1)
    except Exception as exc:  # 日志本身不该拦住程序启动
        print("[日志] 打不开日志文件：", exc)
        return ""

    _orig_out, _orig_err = sys.stdout, sys.stderr
    sys.stdout = _Tee(sys.stdout, _fh)
    sys.stderr = _Tee(sys.stderr, _fh)
    _installed = True
    print(f"[日志] 写入 {path}")
    return str(path)


def stop():
    """把 stdout/stderr 换回原样并关文件——设置里关掉开关时就地生效。"""
    global _fh, _installed
    if not _installed:
        return
    if _orig_out is not None:
        sys.stdout = _orig_out
    if _orig_err is not None:
        sys.stderr = _orig_err
    try:
        if _fh is not None:
            _fh.close()
    except Exception:
        pass
    _fh = None
    _installed = False
    print("[日志] 已停用，只写在控制台")


def latest_log():
    """logs/ 里最近写过的那个文件；一个都没有就返回 None。"""
    try:
        files = [p for p in LOG_DIR.glob("*.log") if p.is_file()]
    except OSError:
        return None
    if not files:
        return None
    return max(files, key=lambda p: p.stat().st_mtime)


def tail(path, limit=400):
    """读日志的尾巴：日志一直在长，取最后 limit 行就够看现场了。"""
    try:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
    except Exception:
        return []
    lines = text.splitlines()
    return lines[-limit:] if limit and len(lines) > limit else lines


def log_path(name="AuroraEcho"):
    """当天日志的路径，没有就返回空串。"""
    return str(LOG_DIR / f"{name}-{datetime.now():%Y-%m-%d}.log") if LOG_DIR.exists() else ""
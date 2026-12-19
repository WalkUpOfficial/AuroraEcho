"""读本机文件 / 列目录。

一个工具一个文件，靠模块顶上的 NAME / TITLE / PERM / DESC / ARGS 说话，
registry 扫一遍就能拼出给模型看的工具表，不用在别处再写一遍。
"""

from pathlib import Path

# ---------------- 可调常量：全部来自 config/params.json 的 tool-read-file 节 ----------------
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[2]))
import conf as _conf
# ---- 以下是 config/params.json 的默认值；conf.apply 会用那里的真实内容覆盖
# 只给静态检查和「配置丢了」兜底，改数值请改 config/params.json。
ARGS = {'path': {'type': 'string', 'description': '绝对路径，例如 C:\\Users\\name\\a.py 或 D:\\code'}}
DESC = '读取本机文本文件的内容；传目录路径时列出里面的文件。'
NAME = 'read_file'
PERM = 'perm read file'
REQUIRED = ['path']
TITLE = '文件读取'

_conf.apply(globals(), "tool-read-file")

MAX_BYTES = 1024 * 1024 * 1024  # 超过 1 GB 直接不读，别把内存拉爆


def run(path, limit=3000):
    print(f"[FILE] 读取 {path}")
    try:
        p = Path(path).expanduser()
        if not p.is_absolute():
            p = Path.cwd() / p
        p = p.resolve()

        if p.is_dir():
            print(f"[FILE] 列出目录 {p}")
            items = sorted(p.iterdir(), key=lambda x: (x.is_file(), x.name.lower()))[:60]
            if not items:
                return "（空目录）"
            return "\n".join(f"{'[目录]' if i.is_dir() else '[文件]'} {i.name}" for i in items)

        if not p.exists():
            print(f"[WARN] 路径不存在 {p}")
            return f"（路径不存在：{p}）"
        if p.stat().st_size > MAX_BYTES:
            print(f"[WARN] 文件太大，拒绝 {p}")
            return "（文件超过 1 GB，拒绝读取）"

        raw = p.read_bytes()
        if b"\x00" in raw[:4096]:
            print(f"[FILE] 二进制，不读 {p.name}")
            return "（二进制文件，无法当作文本读取）"
        for enc in ("utf-8", "gbk", "utf-16"):
            try:
                text = raw.decode(enc)[:limit]
                print(f"[FILE] 读完 {p.name}，{len(text)} 字，编码 {enc}")
                return text
            except UnicodeDecodeError:
                continue
        print(f"[FILE] 编码没认出来，按 latin-1 兜底 {p.name}")
        return raw.decode("latin-1", errors="replace")[:limit]
    except Exception as e:
        print(f"[ERR] 读取失败 {path}：{e}")
        return f"（读取失败：{e}）"

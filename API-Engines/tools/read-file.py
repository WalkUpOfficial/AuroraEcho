"""读本机文件 / 列目录。

一个工具一个文件，靠模块顶上的 NAME / TITLE / PERM / DESC / ARGS 说话，
registry 扫一遍就能拼出给模型看的工具表，不用在别处再写一遍。
"""

from pathlib import Path

NAME = "read_file"
TITLE = "文件读取"
PERM = "perm read file"
DESC = "读取本机文本文件的内容；传目录路径时列出里面的文件。"
ARGS = {
    "path": {"type": "string", "description": "绝对路径，例如 C:\\Users\\name\\a.py 或 D:\\code"},
}
REQUIRED = ["path"]

MAX_BYTES = 1024 * 1024 * 1024  # 超过 1 GB 直接不读，别把内存拉爆


def run(path, limit=3000):
    try:
        p = Path(path).expanduser()
        if not p.is_absolute():
            p = Path.cwd() / p
        p = p.resolve()

        if p.is_dir():
            items = sorted(p.iterdir(), key=lambda x: (x.is_file(), x.name.lower()))[:60]
            if not items:
                return "（空目录）"
            return "\n".join(f"{'[目录]' if i.is_dir() else '[文件]'} {i.name}" for i in items)

        if not p.exists():
            return f"（路径不存在：{p}）"
        if p.stat().st_size > MAX_BYTES:
            return "（文件超过 1 GB，拒绝读取）"

        raw = p.read_bytes()
        if b"\x00" in raw[:4096]:
            return "（二进制文件，无法当作文本读取）"
        for enc in ("utf-8", "gbk", "utf-16"):
            try:
                return raw.decode(enc)[:limit]
            except UnicodeDecodeError:
                continue
        return raw.decode("latin-1", errors="replace")[:limit]
    except Exception as e:
        return f"（读取失败：{e}）"
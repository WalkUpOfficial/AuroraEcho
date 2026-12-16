"""写、改、删、移动本机文件。

这条权限最危险，所以默认关闭；开着的时候也只做用户明确点名的事，
不做批量清理之类的自作主张。
"""

import shutil
from pathlib import Path

NAME = "write_file"
TITLE = "操控本地文件"
PERM = "perm write file"
DESC = "新建或改写本机文件、建目录、复制、移动、删除。用户点名要动某个文件时才能调用。"
ARGS = {
    "action": {
        "type": "string",
        "enum": ["write", "append", "mkdir", "copy", "move", "delete"],
        "description": "write 覆盖写 / append 追加 / mkdir 建目录 / copy 复制 / move 移动 / delete 删除",
    },
    "path": {"type": "string", "description": "目标路径（绝对路径）"},
    "content": {"type": "string", "description": "write、append 时写进去的文本"},
    "target": {"type": "string", "description": "copy、move 时的目的地路径"},
}
REQUIRED = ["action", "path"]


def run(action, path, content="", target=""):
    print(f"[FILE] 文件操作 {action} → {path}")
    try:
        p = Path(path).expanduser()
        if not p.is_absolute():
            p = Path.cwd() / p
        p = p.resolve()

        if action == "write":
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding="utf-8")
            print(f"[FILE] 写入 {p}，{len(content)} 字")
            return f"（已写入 {p}，{len(content)} 字）"
        if action == "append":
            p.parent.mkdir(parents=True, exist_ok=True)
            with p.open("a", encoding="utf-8") as f:
                f.write(content)
            print(f"[FILE] 追加 {p}，{len(content)} 字")
            return f"（已追加到 {p}，{len(content)} 字）"
        if action == "mkdir":
            p.mkdir(parents=True, exist_ok=True)
            print(f"[FILE] 建目录 {p}")
            return f"（已建目录 {p}）"
        if action in ("copy", "move"):
            if not target:
                print("[WARN] 缺 target，不动文件")
                return "（缺 target：要复制/移动到哪）"
            q = Path(target).expanduser().resolve()
            if p.is_dir():
                q = q / p.name
            q.parent.mkdir(parents=True, exist_ok=True)
            (shutil.copy2 if action == "copy" else shutil.move)(str(p), str(q))
            print(f"[FILE] {action} {p} → {q}")
            return f"（已{'复制' if action == 'copy' else '移动'}到 {q}）"
        if action == "delete":
            if p.is_dir():
                shutil.rmtree(p)
            else:
                p.unlink()
            print(f"[FILE] 删除 {p}")
            return f"（已删除 {p}）"
        print(f"[WARN] 不认识的动作 {action}")
        return f"（不认识的动作：{action}）"
    except Exception as e:
        print(f"[ERR] 文件操作失败 {action} {path}：{e}")
        return f"（操作失败：{e}）"
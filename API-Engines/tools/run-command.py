"""跑命令、看进程。

这条权限等于把整台机器交出去，默认关闭。执行时有超时，输出截断，
免得一次 ping 把界面挂住。
"""

import subprocess
import sys

NAME = "run_command"
TITLE = "操控系统"
PERM = "perm system"
DESC = "在本机执行一条命令并返回输出；也能列出正在运行的进程。用户明确要求时才调用。"
ARGS = {
    "command": {"type": "string", "description": "要执行的命令行，例如 dir 或 python --version"},
    "timeout": {"type": "integer", "description": "最多等多少秒，默认 20"},
}
REQUIRED = ["command"]

TIMEOUT = 20
OUT_LIMIT = 4000


def run(command, timeout=TIMEOUT):
    timeout = max(1, min(int(timeout or TIMEOUT), 120))
    print(f"[CMD] 执行 {command}（限 {timeout} 秒）")
    try:
        done = subprocess.run(
            command,
            shell=True,
            capture_output=True,
            timeout=timeout,
            text=True,
            encoding=sys.getfilesystemencoding(),
            errors="replace",
        )
        text = (done.stdout or "") + (done.stderr or "")
        text = text.strip() or "（没有输出）"
        print(f"[CMD] 退出码 {done.returncode}，输出 {len(text)} 字")
        return f"[退出码 {done.returncode}]\n{text[:OUT_LIMIT]}"
    except subprocess.TimeoutExpired:
        print(f"[WARN] 命令超时：{command}")
        return f"（超过 {timeout} 秒没跑完，已掐掉）"
    except Exception as e:
        print(f"[ERR] 命令执行失败：{e}")
        return f"（执行失败：{e}）"
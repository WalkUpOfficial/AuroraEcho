"""跑命令、看进程。

这条权限等于把整台机器交出去，默认关闭。执行时有超时，输出截断，
免得一次 ping 把界面挂住。
"""

import subprocess
import sys

# ---------------- 可调常量：全部来自 config/params.json 的 tool-run-command 节 ----------------
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[2]))
import conf as _conf
_conf.apply(globals(), "tool-run-command")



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

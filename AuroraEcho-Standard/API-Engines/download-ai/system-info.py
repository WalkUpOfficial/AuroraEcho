"""摸清这台机器的底子，再决定哪些模型能装。

显存算法：nvidia-smi 拿总显存（MB），减掉 RESERVE_GB 的余量，
剩下的够模型多大就推荐多大。摸不到就返回 0，设置窗口那边会把所有模型放开但标一行提示。
"""

import subprocess

# ---------------- 可调常量：全部来自 config/params.json 的 system-info 节 ----------------
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[2]))
import conf as _conf
# ---- 以下是 config/params.json 的默认值；conf.apply 会用那里的真实内容覆盖
# 只给静态检查和「配置丢了」兜底，改数值请改 config/params.json。
CATALOG = [['qwen2.5:4b', 2.6, '轻快，日常够用'], ['qwen3:4b', 2.6, '新一点的 4B，会思考'], ['qwen2.5:7b', 4.7, '综合最稳的 7B'], ['qwen3:8b', 5.2, '当前默认，思考型'], ['deepseek-r1:8b', 5.2, '推理见长的 8B'], ['llama3.2:3b', 2.0, '最小，跑得飞快'], ['gemma3:4b', 3.3, '谷歌系，文风克制'], ['deepseek-r1:1.5b', 1.1, '应急用，显存再紧也能塞']]
RESERVE_GB = 2.0

_conf.apply(globals(), "system-info")

# 模型货架：(名字, 大致体积 GB, 一句话说明)


def vram_total_gb():
    """总显存（GB）。查不到就 0。"""
    mb = _nvidia_smi_mb()
    if not mb:
        print("[INFO] nvidia-smi 没读到，改问 WMI")
        mb = _wmi_bytes() // (1024 * 1024)
    print(f"[INFO] 总显存 {round(mb / 1024, 1) if mb else 0.0} GB")
    return round(mb / 1024, 1) if mb else 0.0


def _nvidia_smi_mb():
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=6,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        first = out.stdout.strip().splitlines()[0]
        return int(float(first))
    except Exception as exc:
        print(f"[INFO] nvidia-smi 用不了：{exc}")
        return 0


def _wmi_bytes():
    """没有 nvidia-smi 时兜底；核显常常报不准，只当参考。"""
    try:
        out = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                "(Get-CimInstance Win32_VideoController | "
                "Measure-Object -Property AdapterRAM -Maximum).Maximum",
            ],
            capture_output=True,
            text=True,
            timeout=10,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return int(out.stdout.strip() or 0)
    except Exception as exc:
        print(f"[INFO] WMI 也读不到显存：{exc}")
        return 0


def usable_gb():
    """能拿来跑模型的显存：总数减掉预留，最少给 0。"""
    total = vram_total_gb()
    return round(max(0.0, total - RESERVE_GB), 1) if total else 0.0


def fits(size_gb, usable=None):
    """这个模型装不装得下。摸不到显存时一律放行（让用户自己决定）。"""
    usable = usable_gb() if usable is None else usable
    if not vram_total_gb():
        print(f"[INFO] 显存摸不到，{size_gb}G 的模型直接放行")
        return True
    ok = size_gb <= usable
    print(f"[INFO] {size_gb}G 的模型 {'装得下' if ok else '装不下'}（可用 {usable}G）")
    return ok


if __name__ == "__main__":
    print("总显存 GB:", vram_total_gb())
    print("可用 GB:", usable_gb())
    for name, size, note in CATALOG:
        print(f"  {name:16s} {size:4.1f}G  {'✓' if fits(size) else '✗'}  {note}")

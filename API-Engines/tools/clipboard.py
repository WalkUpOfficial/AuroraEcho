"""读剪贴板 / 往剪贴板写。

用 Windows 自己的 API（ctypes），不拉 Qt、不拉 tkinter，
这样在任何进程里都能用。
"""

import ctypes
import time

NAME = "clipboard"
TITLE = "剪贴板"
PERM = "perm clipboard"
DESC = "读取当前剪贴板里的文字，或把一段文字放进剪贴板。"
ARGS = {
    "action": {"type": "string", "enum": ["read", "write"], "description": "read 读 / write 写"},
    "text": {"type": "string", "description": "write 时要放进去的文字"},
}
REQUIRED = ["action"]

CF_UNICODETEXT = 13
user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

# 不加这几句，64 位的句柄会被截成 32 位，一写就 access violation
kernel32.GlobalAlloc.restype = ctypes.c_void_p
kernel32.GlobalAlloc.argtypes = [ctypes.c_uint, ctypes.c_size_t]
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
user32.GetClipboardData.restype = ctypes.c_void_p
user32.GetClipboardData.argtypes = [ctypes.c_uint]
user32.SetClipboardData.restype = ctypes.c_void_p
user32.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]


def _open(retry=6, wait=0.02):
    """刚写完马上再开，会被自己上一次的占用挡一下，所以重试几次。"""
    for _ in range(retry):
        if user32.OpenClipboard(None):
            return True
        time.sleep(wait)
    return False


def read():
    print("[CLIP] 读剪贴板")
    if not _open():
        print("[WARN] 剪贴板被占着，读不了")
        return "（剪贴板被别的程序占着）"
    try:
        handle = user32.GetClipboardData(CF_UNICODETEXT)
        if not handle:
            print("[CLIP] 剪贴板里没文字")
            return "（剪贴板里没有文字）"
        ptr = kernel32.GlobalLock(handle)
        try:
            text = ctypes.wstring_at(ptr) or "（空文本）"
            print(f"[CLIP] 读到 {len(text)} 字")
            return text
        finally:
            kernel32.GlobalUnlock(handle)
    finally:
        user32.CloseClipboard()


def write(text):
    print(f"[CLIP] 写剪贴板，{len(text or '')} 字")
    if not _open():
        print("[WARN] 剪贴板被占着，写不进")
        return "（剪贴板被别的程序占着）"
    try:
        user32.EmptyClipboard()
        buf = ctypes.create_unicode_buffer(text or " ")
        size = ctypes.sizeof(buf)
        handle = kernel32.GlobalAlloc(0x0042, size)  # GMEM_MOVEABLE | GMEM_ZEROINIT
        if not handle:
            print("[ERR] 剪贴板拿不到内存")
            return "（拿不到内存）"
        ptr = kernel32.GlobalLock(handle)
        if not ptr:
            print("[ERR] 剪贴板那块内存锁不住")
            return "（锁不住那块内存）"
        ctypes.memmove(ptr, ctypes.addressof(buf), size)
        kernel32.GlobalUnlock(handle)
        user32.SetClipboardData(CF_UNICODETEXT, handle)
        print("[CLIP] 已写进剪贴板")
        return f"（已写入剪贴板，{len(text)} 字）"
    finally:
        user32.CloseClipboard()


def run(action, text=""):
    print(f"[CLIP] 动作 {action}")
    try:
        if action == "read":
            return read()
        if action == "write":
            return write(text)
        print(f"[WARN] 不认识的剪贴板动作 {action}")
        return f"（不认识的动作：{action}）"
    except Exception as e:
        print(f"[ERR] 剪贴板操作失败：{e}")
        return f"（剪贴板操作失败：{e}）"
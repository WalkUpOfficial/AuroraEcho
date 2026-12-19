"""工具台：把这个文件夹里的每个 .py 当成一个工具，拼成模型能看懂的清单。

为什么要有它：工具的定义只能有一份。放两份的话，改了一处忘了另一处，
模型会去调一个早就改名或者已经删掉的工具，然后就卡在那里反复瞎调。

每个工具文件顶部写四个常量就够了：

    NAME     模型看到的函数名，比如 read_file
    TITLE    给设置页显示的中文名，比如 文件读取
    PERM     对应的权限配置键，比如 "perm read file"
    DESC     一句话说明，模型靠它判断什么时候该用
    ARGS     参数表（JSON Schema 里 properties 那层）
    REQUIRED 必填参数名列表

再写一个 run(**args) 干实事，返回字符串。
"""

import importlib.util
import json
import sys
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent
ROOT = TOOLS_DIR.parents[1]
CONFIG_PATH = ROOT / "config" / "startup" / "AuroraEcho.json"

# 文件名的排序就是给模型看的顺序：先读，再看，再搜，再动，最后是系统
ORDER = [
    "read-file.py",
    "web-page.py",
    "web-search.py",
    "write-file.py",
    "clipboard.py",
    "run-command.py",
    "screen.py",
    "surface.py",
]

_cache = {}
print(f"[TOOL] 工具台就绪，目录 {TOOLS_DIR.name}")


def _load(path):
    """按文件路径加载，文件名带减号，不能直接 import。"""
    key = str(path)
    if key in _cache:
        return _cache[key]
    print(f"[TOOL] 装载工具文件 {path.name}")
    name = "ae_tool_" + path.stem.replace("-", "_")
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module  # 让模块内部的相对引用能找到自己
    spec.loader.exec_module(module)
    _cache[key] = module
    return module


def _files():
    found = [TOOLS_DIR / n for n in ORDER if (TOOLS_DIR / n).exists()]
    extra = sorted(p for p in TOOLS_DIR.glob("*.py") if p.name not in ORDER)
    return found + [p for p in extra if not p.name.startswith("_")]


def tools():
    """全部工具（不管权限开没开），给设置页和调试用。"""
    print("[TOOL] 清点工具")
    out = []
    for path in _files():
        try:
            m = _load(path)
        except Exception as exc:
            print(f"[ERR] 工具文件装不上 {path.name}：{exc}")
            continue
        if not hasattr(m, "NAME") or not hasattr(m, "run"):
            continue
        out.append(
            {
                "name": m.NAME,
                "title": getattr(m, "TITLE", m.NAME),
                "perm": getattr(m, "PERM", ""),
                "desc": getattr(m, "DESC", ""),
                "module": m,
            }
        )
    return out


def load_cfg():
    try:
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def allowed(cfg, tool):
    """没配这个键就当关着；总开关关掉的话，一个都不放行。"""
    if not cfg.get("tools enabled", True):
        return False
    perm = tool.get("perm")
    return bool(cfg.get(perm, False)) if perm else True


def definitions(cfg=None):
    """给模型看的工具表，只包含权限开着的那些。"""
    cfg = load_cfg() if cfg is None else cfg
    out = []
    for tool in tools():
        if not allowed(cfg, tool):
            continue
        m = tool["module"]
        out.append(
            {
                "type": "function",
                "function": {
                    "name": m.NAME,
                    "description": m.DESC,
                    "parameters": {
                        "type": "object",
                        "properties": getattr(m, "ARGS", {}),
                        "required": getattr(m, "REQUIRED", []),
                    },
                },
            }
        )
    return out


def system_hint(cfg=None):
    """给系统提示用的一段话：现在能用哪些工具。"""
    names = [t["title"] for t in tools() if allowed(load_cfg() if cfg is None else cfg, t)]
    if not names:
        return "当前没有开任何工具权限，所有问题只能用你自己的知识回答，不许假装查过。"
    return (
        "你能调用的工具：" + "、".join(names) + "。\n"
        "必须真的调用工具拿到内容再回答，绝不允许凭记忆编造网页或文件里的内容。"
    )


def take_image():
    """刚才那次调用有没有顺手留下一张图（截屏工具会留），取走就清掉。"""
    for tool in tools():
        grab = getattr(tool["module"], "take_image", None)
        if grab is None:
            continue
        path = grab()
        if path:
            print(f"[TOOL] 带出一张图 {Path(path).name}")
            return str(path)
    return ""


def call(name, args=None):
    """按名字执行，参数不对就把错误当结果还回去，别让上层崩。"""
    args = args or {}
    print(f"[TOOL] 调用 {name}，参数 {len(args)} 个")
    for tool in tools():
        if tool["name"] != name:
            continue
        try:
            result = str(tool["module"].run(**args))
            print(f"[TOOL] {name} 完成，回 {len(result)} 字")
            return result
        except TypeError as e:
            print(f"[ERR] {name} 参数不对：{e}")
            return f"（参数不对：{e}）"
        except Exception as e:
            print(f"[ERR] {name} 执行失败：{e}")
            return f"（{name} 执行失败：{e}）"
    print(f"[WARN] 未知工具 {name}")
    return f"（未知工具：{name}）"


if __name__ == "__main__":
    cfg = load_cfg()
    for t in tools():
        print(f"{t['name']:<14}{t['title']:<8}{'开' if allowed(cfg, t) else '关'}  {t['perm']}")
    print("权限开着的有", len(definitions(cfg)), "个")
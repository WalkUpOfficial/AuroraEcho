"""DeepSeek 引擎。

所有 OpenAI 兼容的服务（OpenAI 自己、Qwen、Kimi、DeepSeek、豆包……）走的都是
同一套 /chat/completions，所以这几个文件长得几乎一样，只换 BASE_URL 和默认模型。
工具调用循环抽在 agent-loop.py 里，五家共用一份，别各写一遍。
"""

import importlib.util
import sys
from pathlib import Path

# ---------------- 可调常量：全部来自 config/params.json 的 deepseek 节 ----------------
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))
import conf as _conf
# ---- 以下是 config/params.json 的默认值；conf.apply 会用那里的真实内容覆盖
# 只给静态检查和「配置丢了」兜底，改数值请改 config/params.json。
BASE_URL = 'https://api.deepseek.com/v1'
MODEL = 'deepseek-chat'
NAME = 'DeepSeek'

_conf.apply(globals(), "deepseek")
print(f"[AI] {NAME} 引擎就绪，默认模型 {MODEL}")

_name = "ae_loop_deepseek"
_spec = importlib.util.spec_from_file_location(
    _name, Path(__file__).resolve().with_name("agent-loop.py")
)
_loop = importlib.util.module_from_spec(_spec)
sys.modules[_name] = _loop
_spec.loader.exec_module(_loop)


def chat(prompt, api_key, model=None, base_url=None, timeout=60):
    """问一句，拿回整段回答；中间模型要调工具就调，最多四轮。"""
    return _loop.run(prompt, NAME, api_key, model or MODEL, base_url or BASE_URL, timeout)


if __name__ == "__main__":
    import sys as _sys

    if len(_sys.argv) < 3:
        print("用法: python DeepSeek-ai-engine.py <api_key> <提问>")
    else:
        print(chat(_sys.argv[2], _sys.argv[1]))

"""拉一个网页的正文。

只取文字，图片、脚本、导航条全丢掉，模型能读懂的是内容不是结构。
"""

import urllib.request

from bs4 import BeautifulSoup

# ---------------- 可调常量：全部来自 config/params.json 的 tool-web-page 节 ----------------
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[2]))
import conf as _conf
# ---- 以下是 config/params.json 的默认值；conf.apply 会用那里的真实内容覆盖
# 只给静态检查和「配置丢了」兜底，改数值请改 config/params.json。
ARGS = {'url': {'type': 'string', 'description': '完整网址，必须以 http:// 或 https:// 开头'}}
DESC = '拉取指定网页的正文纯文本。用户给出链接，或需要查看某个网页的具体内容时调用。'
NAME = 'fetch_url'
PERM = 'perm web page'
REQUIRED = ['url']
TITLE = '联网看网页'

_conf.apply(globals(), "tool-web-page")

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"


def run(url, limit=2000):
    print(f"[NET] 拉网页 {url}")
    if not url.lower().startswith(("http://", "https://")):
        print("[WARN] 网址格式不对")
        return "（网址必须以 http:// 或 https:// 开头）"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = resp.read()
            charset = resp.headers.get_content_charset() or "utf-8"
        print(f"[NET] 收到 {len(raw)} 字节，编码 {charset}")
        html = raw.decode(charset, errors="replace")
        soup = BeautifulSoup(html, "html.parser")
        for tag in soup(["script", "style", "nav", "header", "footer", "aside", "form"]):
            tag.decompose()
        text = "\n".join(l.strip() for l in soup.get_text("\n").splitlines() if l.strip())
        print(f"[NET] 正文 {len(text)} 字")
        return text[:limit] if text else "（无法提取到正文）"
    except Exception as e:
        print(f"[ERR] 网页拉取失败 {url}：{e}")
        return f"（拉取失败：{e}）"

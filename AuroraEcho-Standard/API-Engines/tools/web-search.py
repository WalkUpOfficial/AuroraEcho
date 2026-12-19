"""联网搜关键词，只回标题 + 链接 + 摘要。

走 DuckDuckGo 的 html 版（不需要 key）。国内网络大概率连不上，
连不上就把原因老实写回去，别装作搜到了。
"""

import urllib.parse
import urllib.request

from bs4 import BeautifulSoup

# ---------------- 可调常量：全部来自 config/params.json 的 tool-web-search 节 ----------------
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[2]))
import conf as _conf
# ---- 以下是 config/params.json 的默认值；conf.apply 会用那里的真实内容覆盖
# 只给静态检查和「配置丢了」兜底，改数值请改 config/params.json。
ARGS = {'query': {'type': 'string', 'description': '搜索关键词'}, 'count': {'type': 'integer', 'description': '要几条，默认 5，最多 10'}}
DESC = '联网搜索关键词，返回若干条标题、链接和摘要。需要最新消息或不知道去哪个网站找时调用。'
NAME = 'web_search'
PERM = 'perm web search'
REQUIRED = ['query']
TITLE = '联网搜索'

_conf.apply(globals(), "tool-web-search")

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"


def run(query, count=5):
    count = max(1, min(int(count or 5), 10))
    print(f"[NET] 搜索「{query}」，要 {count} 条")
    url = "https://html.duckduckgo.com/html/?q=" + urllib.parse.quote(query)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=20) as resp:
            html = resp.read().decode("utf-8", errors="replace")
    except Exception as e:
        print(f"[ERR] 搜索请求失败：{e}")
        return f"（搜索失败，可能是网络连不通：{e}）"

    soup = BeautifulSoup(html, "html.parser")
    out = []
    for block in soup.select(".result")[:count]:
        a = block.select_one(".result__a")
        if a is None:
            continue
        title = a.get_text(" ", strip=True)
        href = a.get("href", "")
        # DDG 给的是跳转链接，把真地址从 uddg 参数里掏出来
        if "uddg=" in href:
            href = urllib.parse.unquote(href.split("uddg=")[-1].split("&")[0])
        snippet = block.select_one(".result__snippet")
        desc = snippet.get_text(" ", strip=True) if snippet else ""
        out.append(f"{len(out) + 1}. {title}\n   {href}\n   {desc}")

    print(f"[NET] 收到 {len(out)} 条")
    return "\n".join(out) if out else "（没搜到结果，可能被拦了）"

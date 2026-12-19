"""Ollama 模型下载服务。

只干三件事：查装了什么、量机器能跑多大、把模型拉下来。
拉的过程把进度写进 Temp.state，设置窗口那边只管读，不碰网络。

用法（在设置窗口里是丢进线程跑的）：
    import 这个文件 → pull("qwen3:8b")
"""

import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # 仓库根目录（AuroraEcho）
ENGINES = Path(__file__).resolve().parents[1]  # API-Engines，进度台 state.py 就在这儿
for p in (ROOT, ENGINES):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import state as Temp  # noqa: E402  ← API-Engines/state.py，进度台

# ---------------- 可调常量：全部来自 config/params.json 的 pull-model 节 ----------------
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[2]))
import conf as _conf
# ---- 以下是 config/params.json 的默认值；conf.apply 会用那里的真实内容覆盖
# 只给静态检查和「配置丢了」兜底，改数值请改 config/params.json。
HOST = 'http://127.0.0.1:11434'

_conf.apply(globals(), "pull-model")


def _request(path, payload=None, timeout=10):
    """打 Ollama 的本地 HTTP 接口；GET 和 POST 都走这一个。"""
    url = HOST + path
    print(f"[DOWNLOAD] {('POST' if payload is not None else 'GET')} {path}")
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url, data=data, headers={"Content-Type": "application/json"}, method="GET" if data is None else "POST"
    )
    return urllib.request.urlopen(req, timeout=timeout)


def alive(timeout=1.5):
    """Ollama 服务在不在。"""
    try:
        with _request("/api/tags", timeout=timeout) as resp:
            ok = resp.status == 200
            print(f"[DOWNLOAD] Ollama 在线：{ok}")
            return ok
    except Exception as exc:
        print(f"[DOWNLOAD] Ollama 没在跑：{exc}")
        return False


def installed_models():
    """已经装好的模型名列表；服务没起来就返回空。"""
    try:
        with _request("/api/tags", timeout=3) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:
        print(f"[DOWNLOAD] 读不到已装模型：{exc}")
        return []
    names = []
    for item in data.get("models", []):
        name = item.get("name") or item.get("model") or ""
        if name:
            names.append(name)
    return names


def pull(model):
    """拉一个模型下来，边拉边把百分比写进 Temp.state。

    拿的是 /api/pull 的流式返回，每条 JSON 一行：
      {"status": "pulling manifest"}
      {"status": "downloading", "digest": "...", "total": 123, "completed": 45}
    一个模型通常由好几层组成，所以按"所有层加起来"算总进度，
    不然进度条会在每层之间来回跳。
    """
    Temp.start_pull(model)
    print(f"[DOWNLOAD] 开始拉模型 {model}")
    layers = {}  # digest -> [completed, total]
    last_write = 0.0

    try:
        with _request("/api/pull", {"model": model, "stream": True}, timeout=60) as resp:
            for raw in resp:
                if not raw.strip():
                    continue
                try:
                    item = json.loads(raw.decode("utf-8"))
                except Exception:
                    continue

                if item.get("error"):
                    Temp.finish_pull(item["error"])
                    return False

                status = item.get("status", "")
                digest = item.get("digest")
                total = item.get("total") or 0
                done = item.get("completed") or 0

                if digest and total:
                    layers[digest] = [done, total]
                    have = sum(c for c, _ in layers.values())
                    want = sum(t for _, t in layers.values())
                    percent = (have / want * 100.0) if want else 0.0
                else:
                    percent = Temp.get_state()["percent"]

                now = time.time()
                if now - last_write > 0.08 or status != Temp.get_state()["status"]:
                    # 每 80ms 写一次就够看了，写太勤反而拖慢解析
                    Temp.set_state(percent=round(percent, 2), status=status)
                    last_write = now

                if status == "success":
                    break

        Temp.finish_pull()
        print(f"[DOWNLOAD] {model} 拉完了")
        return True
    except urllib.error.URLError as e:
        print(f"[ERR] 连不上 Ollama：{e.reason}")
        Temp.finish_pull(f"连不上 Ollama：{e.reason}")
        return False
    except Exception as e:
        print(f"[ERR] 模型下载失败：{e}")
        Temp.finish_pull(f"下载失败：{e}")
        return False


def remove(model):
    """删掉一个模型，给"已安装"那一行留个入口。"""
    print(f"[DOWNLOAD] 删除模型 {model}")
    try:
        with _request("/api/delete", {"model": model}, timeout=15) as resp:
            resp.read()
        return True
    except Exception as exc:
        print(f"[ERR] 删除模型失败：{exc}")
        return False


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else "qwen3:8b"
    print("服务在线:", alive())
    print("已装:", installed_models())
    pull(target)
    print(Temp.get_state())

# ================= 临时状态台 =================
# 给设置窗口和下载服务之间搭的一座桥：谁都能写，谁都能读，读的人自己轮询。
# 这么做的原因是下载那摊子（HTTP 流、量进度）不该压到 UI 线程上，
# 塞进 API-Engines/download-ai 里自己跑，设置窗口只管读这里的一个数字。

import time as _time

state = {
    "model": "",  # 正在下载的模型名
    "percent": 0.0,  # 0~100，按已下字节 / 总字节算
    "status": "",  # 服务端原样返回的阶段文案
    "done": False,  # 下完没有
    "error": "",  # 出错原因，空串表示没事
    "updated": 0.0,  # 最后一次更新的时间戳，用来判断是不是卡住了
}


def set_state(**kw):
    """改一项或几项，顺手盖个时间戳。"""
    print(f"[STATE] 更新 {', '.join(kw)}")
    state.update(kw)
    state["updated"] = _time.time()


def get_state():
    """拿一份拷贝，免得调用方改坏原件。"""
    return dict(state)


def start_pull(model):
    """开始下载：清掉上一轮的残留，只留模型名。"""
    print(f"[STATE] 开始拉模型 {model}")
    state.update(
        {"model": model, "percent": 0.0, "status": "pulling manifest", "done": False, "error": ""}
    )
    state["updated"] = _time.time()


def finish_pull(error=""):
    """收工：成功就是 100%，失败留原因。"""
    print(f"[STATE] 拉取结束，{'失败：' + error if error else '成功'}")
    state.update(
        {"percent": 100.0 if not error else state["percent"], "done": not error, "error": error}
    )
    state["updated"] = _time.time()


def clear():
    """清空，一开始或关窗时用。"""
    print("[STATE] 清空状态台")
    state.update(
        {"model": "", "percent": 0.0, "status": "", "done": False, "error": "", "updated": 0.0}
    )
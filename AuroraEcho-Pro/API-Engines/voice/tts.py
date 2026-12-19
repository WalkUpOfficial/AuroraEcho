"""嘴：把回答念出来。

四套嗓子，在设置 → 高级操作里选：
  系统自带  Windows 的 System.Speech（离线、零依赖，声音偏机械但稳）
  Edge TTS  微软在线神经音色（edge-tts），最自然；晓晓那一档最接近曼波那种少女音
  本地离线  assets/models 里的本地神经嗓音（sherpa-onnx），断网也能念
  关闭      不念

选哪套、哪个音色都落在 config/startup/AuroraEcho.json，主程序每 2 秒重读一次，
设置里改完不用重启。念之前先把 Markdown 符号、代码块、链接摘掉，
不然「星号星号」也会被念出来。
"""

import asyncio
import os
import re
import shutil
import subprocess
import tempfile
import time
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # API-Engines/voice -> 仓库根

# ---------------- 可调常量：全部来自 config/ 下 ----------------
import sys as _sys

_sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # 从别处启动也能找到 conf.py
import conf as _conf

# ---- 以下是 config/params.json 的默认值；conf.apply 会用那里的真实内容覆盖
# 只给静态检查和「配置丢了」兜底，改数值请改 config/params.json。
DEFAULT_ENGINE = '系统自带'
EDGE_VOICES = [['晓晓 · 温柔亲和（默认，曼波那档）', 'zh-CN-XiaoxiaoNeural'], ['晓伊 · 少女音', 'zh-CN-XiaoyiNeural'], ['云希 · 青年男声', 'zh-CN-YunxiNeural'], ['云扬 · 少年感', 'zh-CN-YunyangNeural']]
LOCAL_ENGINE = '本地离线'
# 只留 piper 小丫（20MB）：kokoro 那 154MB 已经整包砍掉，不再找
LOCAL_MODELS = ['vits-piper-zh_CN-xiao_ya-medium-int8']
# piper 一个模型就一个嗓子，名字只用来显示
LOCAL_VOICES = {'小丫': 0}
LOCAL_VOICE = '小丫'

_conf.apply(globals(), "tts")
# 朗读引擎清单在 config/options.json 的 tts_engines 里
ENGINES = tuple(_conf.options("tts_engines"))

# Edge 的在线音色：第一档是少女音，最接近"曼波"那种奶声
DEFAULT_EDGE_VOICE = EDGE_VOICES[0][1]

_NO_WINDOW = 0x08000000  # CREATE_NO_WINDOW：pythonw 下别再弹黑框
_PS_FALLBACK = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"


def _powershell():
    """找到 powershell.exe：PATH 里没有就直接走系统目录那份。"""
    found = shutil.which("powershell") or shutil.which("powershell.exe")
    if found:
        return found
    print(f"[TTS] PATH 里没有 powershell，用系统目录那份：{_PS_FALLBACK}")
    return str(_PS_FALLBACK) if _PS_FALLBACK.exists() else "powershell"


def engine(cfg):
    """配置里选的引擎；认不出来就当系统自带。"""
    name = str((cfg or {}).get("tts engine") or DEFAULT_ENGINE).strip()
    return name if name in ENGINES else DEFAULT_ENGINE


def edge_voice(cfg):
    """Edge 的音色 id；没配或配坏了就用晓伊。"""
    name = str((cfg or {}).get("tts voice") or "").strip()
    known = {value for _, value in EDGE_VOICES}
    return name if name in known else DEFAULT_EDGE_VOICE


def edge_voice_label(value):
    for label, key in EDGE_VOICES:
        if key == value:
            return label
    return EDGE_VOICES[0][0]


def local_voice(cfg):
    """断网时用哪个本地女声：读设置里的「断网音色」，没配就 LOCAL_VOICE。"""
    name = str((cfg or {}).get("local voice") or "").strip()
    return name if name in LOCAL_VOICES else LOCAL_VOICE


def system_voices():
    """本机装了的 SAPI 语音，返回友好名（SelectVoice 就吃这个）。"""
    names = []
    try:
        import winreg
    except Exception:
        print("[TTS] 没有 winreg，只能退回默认嗓子")
        return ["Microsoft Huihui Desktop"]
    roots = (
        (r"SOFTWARE\Microsoft\Speech\Voices\Tokens", winreg.KEY_READ | winreg.KEY_WOW64_64KEY),
        (r"SOFTWARE\Microsoft\Speech_OneCore\Voices\Tokens", winreg.KEY_READ | winreg.KEY_WOW64_64KEY),
    )
    for path, flags in roots:
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path, 0, flags) as root:
                count = winreg.QueryInfoKey(root)[0]
                for i in range(count):
                    try:
                        sub = winreg.EnumKey(root, i)
                        with winreg.OpenKey(root, sub) as item:
                            friendly, _ = winreg.QueryValueEx(item, "")
                        if friendly and friendly not in names:
                            names.append(friendly)
                    except OSError:
                        continue
        except OSError:
            continue
    print(f"[TTS] 本机 SAPI 语音 {len(names)} 个")
    return names or ["Microsoft Huihui Desktop"]


def clean(text):
    """念之前洗一遍：代码块整段丢掉，剩下的 Markdown 符号摘干净。"""
    body = str(text or "")
    before = len(body)
    body = re.sub(r"```.*?```", "（这里有一段代码，我就不念了）", body, flags=re.S)
    body = re.sub(r"`([^`]*)`", r"\1", body)
    body = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", body)
    body = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", body)
    body = re.sub(r"https?://\S+", "一个链接", body)
    body = re.sub(r"^\s{0,3}#{1,6}\s*", "", body, flags=re.M)
    body = re.sub(r"^\s*[-*+]\s+", "", body, flags=re.M)
    body = re.sub(r"^\s*\d+[.)]\s+", "", body, flags=re.M)
    body = body.replace("**", "").replace("__", "").replace("~~", "")
    body = re.sub(r"[ \t]+", " ", body)
    body = re.sub(r"\n{2,}", "\n", body)
    body = body.strip()
    print(f"[TTS] 洗完稿子：{before} 字 → {len(body)} 字")
    return body


def split(text, limit=48):
    """把整段话切成能一句一句合成的短句。

    整段一起合成，几百字要等好几秒才出声；切开之后第一句一秒内就能开口，
    后面边播边合成，听感上几乎是立刻响应。
    """
    body = re.sub(r"[ \t]*\n+[ \t]*", "。", str(text or "")).strip()
    print(f"[TTS] 切句，原文 {len(body)} 字，单句上限 {limit}")
    parts = []
    for chunk in re.split(r"(?<=[。！？!?；;])", body):
        chunk = chunk.strip()
        if not chunk:
            continue
        if len(chunk) <= limit:
            parts.append(chunk)
            continue
        for piece in re.split(r"(?<=[，,、：:])", chunk):
            piece = piece.strip()
            if not piece:
                continue
            while len(piece) > limit:  # 连逗号都没有的长句，硬切
                parts.append(piece[:limit])
                piece = piece[limit:]
            if piece:
                parts.append(piece)
    merged = []
    for part in parts:  # 太碎的并起来，别一句一句念成结巴
        if merged and len(merged[-1]) + len(part) <= 14:
            merged[-1] += part
        else:
            merged.append(part)
    print(f"[TTS] 切成 {len(merged)} 句：{''.join(str(len(p)) + ' ' for p in merged[:12]).strip()}")
    return merged


def speak_system(text, voice=""):
    """让 Windows 自己念；返回进程句柄，调用方想打断就 terminate()。

    文字走临时文件而不是命令行参数：中文在 -Command 里过一遍编码容易烂。
    """
    text = (text or "").strip()
    if not text:
        return None
    print(f"[TTS] 系统嗓子开念，{len(text)} 字，音色 {voice or '默认'}")
    tmp = Path(tempfile.gettempdir()) / f"ae_tts_{os.getpid()}_{int(time.time() * 1000)}.txt"
    try:
        tmp.write_text(text, encoding="utf-8")
    except OSError as exc:
        print(f"[ERR] TTS 临时稿写不下去：{exc}")
        return None

    safe_tmp = str(tmp).replace("'", "''")
    safe_voice = str(voice or "").replace("'", "''")
    script = (
        "$ErrorActionPreference='Stop';"
        "Add-Type -AssemblyName System.Speech;"
        "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer;"
        f"if('{safe_voice}'){{try{{$s.SelectVoice('{safe_voice}')}}catch{{}}}};"
        "$s.Rate=0;$s.Volume=100;"
        f"$t=[IO.File]::ReadAllText('{safe_tmp}',[Text.Encoding]::UTF8);"
        "$s.Speak($t);$s.Dispose();"
        f"Remove-Item -LiteralPath '{safe_tmp}' -ErrorAction SilentlyContinue"
    )
    try:
        proc = subprocess.Popen(
            [_powershell(), "-NoProfile", "-NonInteractive", "-Command", script],
            creationflags=_NO_WINDOW,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        print(f"[TTS] 系统嗓子进程已起，pid {proc.pid}")
        return proc
    except Exception as exc:
        print("[TTS] 系统 TTS 起不来：", exc)
        try:
            tmp.unlink()
        except OSError:
            pass
        return None


def synth_edge(text, voice=DEFAULT_EDGE_VOICE):
    """用 Edge 的在线音色合成一段 mp3，返回文件路径（调用方负责播完删掉）。"""
    text = (text or "").strip()
    if not text:
        return ""
    print(f"[TTS] Edge 合成，{len(text)} 字，音色 {voice}")
    began = time.perf_counter()
    import edge_tts  # 只在真要用的时候才 import，没装也不影响系统朗读

    out = Path(tempfile.gettempdir()) / f"ae_edge_{os.getpid()}_{int(time.time() * 1000)}.mp3"

    async def run():
        comm = edge_tts.Communicate(text, voice, rate="+0%", volume="+0%", pitch="+0Hz")
        await comm.save(str(out))

    asyncio.run(run())
    if not out.exists() or out.stat().st_size == 0:
        print("[ERR] Edge 没产出音频")
        raise RuntimeError("Edge TTS 没有产出音频")
    print(f"[TTS] Edge 音频就绪，{out.stat().st_size} 字节，用时 {time.perf_counter() - began:.2f} 秒")
    return str(out)


# ---------------- 本地离线嗓子（sherpa-onnx + assets/models） ----------------
# 只用 piper 的 vits-...-xiao_ya-medium-int8（20MB）：kokoro 那套 154MB 已经整包删掉，
# 一句话合成 0.9 秒左右，快且够用；音色和 Edge 晓晓不同，介意就联网走 Edge。
_local_tts = None  # 模型加载要一秒，建一次就留着复用


def local_dir():
    """assets/models 下第一个真能用的本地嗓音目录；没装就 None。"""
    for name in LOCAL_MODELS:
        path = ROOT / "assets" / "models" / name
        if path.is_dir() and any(path.glob("*.onnx")):
            print(f"[TTS] 找到本地嗓音 {name}")
            return path
    print("[TTS] assets/models 里没有本地嗓音")
    return None


def local_ready():
    """离线嗓子在不在：设置界面和降级逻辑都靠它判断。"""
    ready = local_dir() is not None
    print(f"[TTS] 本地嗓子可用？{ready}")
    return ready


def local_sid(voice=""):
    """当前挑的本地女声对应哪个说话人号；叫不上名就回到默认那个。"""
    name = str(voice or "").strip() or LOCAL_VOICE
    sid = LOCAL_VOICES.get(name, LOCAL_VOICES[LOCAL_VOICE])
    print(f"[TTS] 本地女声 {name} → 说话人 {sid}")
    return sid


def _local_engine():
    """把本地嗓音模型装起来；装不上就抛，让上层退到别的嗓子。"""
    global _local_tts
    if _local_tts is not None:
        return _local_tts
    path = local_dir()
    if path is None:
        raise RuntimeError("本地嗓音模型没装")
    print(f"[TTS] 加载本地嗓音 {path.name}")
    began = time.perf_counter()
    import sherpa_onnx

    onnx = next(path.glob("*.onnx"))
    rules = ",".join(str(p) for p in (path / "date.fst", path / "number.fst") if p.exists())
    config = sherpa_onnx.OfflineTtsConfig(
        model=sherpa_onnx.OfflineTtsModelConfig(
            vits=sherpa_onnx.OfflineTtsVitsModelConfig(
                model=str(onnx),
                lexicon=str(path / "lexicon.txt"),
                tokens=str(path / "tokens.txt"),
            ),
            num_threads=2,
            debug=False,
        ),
        rule_fsts=rules,
        max_num_sentences=1,
    )
    _local_tts = sherpa_onnx.OfflineTts(config)
    print(f"[TTS] 本地嗓音就绪，{_local_tts.sample_rate} Hz，用时 {time.perf_counter() - began:.2f} 秒")
    return _local_tts


def warm_local():
    """预热：开个界面就把模型装上，第一句不用再等 1.4 秒加载。"""
    try:
        _local_engine()
        print("[TTS] 本地嗓子预热完成")
        return True
    except Exception as exc:
        print(f"[TTS] 本地嗓子预热失败：{exc}")
        return False


def synth_local(text, voice=""):
    """离线合成一段 wav，返回文件路径（调用方负责播完删掉）。"""
    text = (text or "").strip()
    if not text:
        return ""
    print(f"[TTS] 本地合成，{len(text)} 字")
    began = time.perf_counter()
    tts = _local_engine()
    import numpy as np

    audio = tts.generate(text, sid=local_sid(voice), speed=1.0)
    if not audio.samples:
        print("[ERR] 本地 TTS 没产出音频")
        raise RuntimeError("本地 TTS 没有产出音频")
    pcm = (np.clip(np.asarray(audio.samples, dtype="float32"), -1.0, 1.0) * 32767).astype("int16")
    out = Path(tempfile.gettempdir()) / f"ae_local_{os.getpid()}_{int(time.time() * 1000)}.wav"
    with wave.open(str(out), "wb") as fp:
        fp.setnchannels(1)
        fp.setsampwidth(2)
        fp.setframerate(audio.sample_rate)
        fp.writeframes(pcm.tobytes())
    print(
        f"[TTS] 本地音频就绪，{out.stat().st_size} 字节，"
        f"{len(pcm) / audio.sample_rate:.2f} 秒，用时 {time.perf_counter() - began:.2f} 秒"
    )
    return str(out)

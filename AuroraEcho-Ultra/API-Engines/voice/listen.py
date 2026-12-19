"""耳朵：唤醒词和指令用同一个模型听，不再分两个——省掉 Vosk 那段"听不清"的折腾。

原来的方案是 Vosk 小模型常驻听唤醒词（42 MB，但中文错字率 23%），
慢半拍、还老把「你好极光」听成别的；现在换成 SenseVoice 一个模型全包：

  1. 一直开着麦，只做端点检测（靠音量判断"开始说话 / 说完了"），不花钱；
  2. 一小段说完（静了 0.9 秒）才把这段音频丢给 SenseVoice 解一次；
  3. 解出来的字里带唤醒词，就当这一句是给它的；没带就当没听见，什么都不做。

好处：只有一段语音才推理，平时 CPU 几乎为 0；坏处：说完要等一下才出字，
所以界面上那个圆先跟着音量蠕动，答话再跟上。

对外还是四个回调，都在监听线程里调用：
  on_level(0~1)  麦克风音量
  on_woke()      听到唤醒词
  on_heard(str)  一句话转好了
  on_status(str) 状态说明
"""

import io
import json
import lzma
import math
import os
import threading
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # API-Engines/voice -> 仓库根
MODEL_DIR = ROOT / "assets" / "models" / "sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17"
MODEL_FILE = MODEL_DIR / "model.int8.onnx"
TOKENS_FILE = MODEL_DIR / "tokens.txt"
KEY_FILE = ROOT / "config" / "ListenKeyWords.json"

# ---------------- 可调常量：全部来自 config/params.json 的 listen 节 ----------------
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[2]))
import conf as _conf
# ---- 以下是 config/params.json 的默认值；conf.apply 会用那里的真实内容覆盖
# 只给静态检查和「配置丢了」兜底，改数值请改 config/params.json。
BLOCK = 3200
KEEP_MODEL = True  # Pro：模型常驻，退出不删、启动不解
MAX_BLOCKS = 75
MIN_RMS = 40
MIN_SPEECH_BLOCKS = 2
MODEL_BYTES = 239233841
PARTS_GLOB = 'model.int8.onnx.xz.*'
PREROLL_BLOCKS = 2
RATE = 16000
SILENCE_BLOCKS = 5
THREADS = 2

_conf.apply(globals(), "listen")


# ---------------- 模型自解压（Pro 版已改成常驻，不再每次解） ----------------
# 标准版仓库里放的是 model.int8.onnx.xz.001~.004 分卷，启动时现解；
# Pro 版把 228 MB 的 onnx 直接摊在盘上，启动只做一次大小校验，零解压时间，
# 退出也不再删（KEEP_MODEL = True）。分卷还在的话仍能兜底解一次。

# 同一进程里，加载线程和耳朵线程都会来要模型；串起来做，保证只解一次。
# 以前临时文件名只带 pid，两条线程撞在同一个 .part 上：一个先换了名，
# 另一个再去换就报 WinError 2「找不到指定的文件」。
_EXTRACT_LOCK = threading.Lock()


class _Chain(io.RawIOBase):
    """把几卷分卷当成一个只读文件：读完一卷自动接下一卷。"""

    def __init__(self, paths):
        super().__init__()
        self._paths = list(paths)
        self._index = -1
        self._fh = None
        self._next()

    def _next(self):
        if self._fh is not None:
            self._fh.close()
            self._fh = None
        self._index += 1
        if self._index < len(self._paths):
            self._fh = open(self._paths[self._index], "rb")

    def readable(self):
        return True

    def readinto(self, buf):
        while self._fh is not None:
            got = self._fh.readinto(buf)
            if got:
                return got
            self._next()  # 这卷读完了，换下一卷
        return 0

    def close(self):
        if self._fh is not None:
            self._fh.close()
            self._fh = None
        super().close()


def model_parts():
    """按 .001 .002 的顺序取分卷，顺序错了拼出来就是坏的。

    Pro 版自己不放分卷（模型常驻），但隔壁标准版有——这边一旦被删干净，
    直接借它的分卷解一次，省得再下一次 146MB。
    """
    parts = sorted(MODEL_DIR.glob(PARTS_GLOB))
    if not parts:
        sibling = MODEL_DIR.parents[3] / "AuroraEcho-Standard" / "assets" / "models" / MODEL_DIR.name
        if sibling.is_dir():
            borrowed = sorted(sibling.glob(PARTS_GLOB))
            if borrowed:
                print(f"[LOAD] 自己没分卷，借标准版的 {len(borrowed)} 卷")
                return borrowed
    print(f"[LOAD] 找到 {len(parts)} 个模型分卷")
    return parts


def _model_ready():
    """磁盘上已经有一份完整可用的模型了吗。"""
    try:
        ready = MODEL_FILE.exists() and MODEL_FILE.stat().st_size == MODEL_BYTES
        if ready:
            print("[LOAD] 模型已在盘上，直接用")
        return ready
    except OSError:
        return False


def _drop_stale_parts(max_age=3600):
    """清掉以前崩溃留下的解压残渣。

    只动一小时以前没再写过的 *.part：另一个实例正在解压的话，
    它的临时文件是滚烫的，不会被误删。
    """
    for leftover in MODEL_DIR.glob("model.int8.onnx.*.part"):
        try:
            if time.time() - leftover.stat().st_mtime > max_age:
                leftover.unlink()
                print("[LOAD] 清掉残留的解压临时文件", leftover.name)
        except OSError:
            pass


def ensure_model(on_status=None):
    """（成功?, 原因）。模型在就直接过；不在就拿分卷解出来。

    整个解压过程用一把进程内的锁串起来：加载线程先来就它解，耳朵线程等着，
    解完直接命中，不会两条线程同时往一个 .part 里写。
    """
    say = on_status or (lambda text: None)
    if _model_ready():
        return True, ""

    with _EXTRACT_LOCK:
        if _model_ready():  # 等锁的时候别人已经解好了
            print("[VOICE] 等锁期间别人已经解好了")
            return True, ""

        _drop_stale_parts()
        parts = model_parts()
        if not parts:
            print(f"[ERR] 语音模型分卷缺失：{MODEL_DIR}")
            return False, f"语音模型缺失：{MODEL_DIR.name}"

        # 临时名带 pid + 随机尾巴：万一真有另一个进程在解，也各写各的
        temp = MODEL_FILE.with_name(
            f"{MODEL_FILE.name}.{os.getpid()}.{uuid.uuid4().hex[:6]}.part"
        )
        say("正在解压语音模型...")
        print(f"[LOAD] 开始解压语音模型，临时文件 {temp.name}")
        total = 0
        last = -10
        try:
            with lzma.open(_Chain(parts), "rb") as src, temp.open("wb") as out:
                while True:
                    block = src.read(4 * 1024 * 1024)
                    if not block:
                        break
                    out.write(block)
                    total += len(block)
                    percent = total * 100 // MODEL_BYTES
                    if percent - last >= 5:  # 每 5% 报一次，别刷屏
                        last = percent
                        say(f"正在解压语音模型 {min(percent, 99)}%")
            if total != MODEL_BYTES:
                raise ValueError(f"解压后 {total} 字节，应为 {MODEL_BYTES}")
            print(f"[LOAD] 解压完成，{total} 字节，开始换名")

            # 另一个实例可能正把这份 onnx 映射着（识别器会把文件占住），
            # 这时换名会报 WinError 32；它要是正好解完并换走了我们那份，
            # 会报 WinError 2。两种都先看盘上是不是已经有完整的一份。
            for attempt in range(6):
                try:
                    os.replace(temp, MODEL_FILE)
                    break
                except (PermissionError, FileNotFoundError):
                    if _model_ready():
                        try:
                            temp.unlink()
                        except OSError:
                            pass
                        say("语音模型已就绪")
                        return True, ""
                    time.sleep(0.3)  # 对方也许正要关，等一下再换
            else:
                if _model_ready():
                    say("语音模型已就绪")
                    return True, ""
                raise PermissionError("模型文件被其他进程占用，换不了名")
            say("语音模型已就绪")
            return True, ""
        except Exception as exc:
            print(f"[ERR] 模型解压失败：{exc}")
            try:
                temp.unlink()
            except OSError:
                pass
            return False, f"模型解压失败：{exc}"


def purge_model(verbose=True):
    """退出清理。

    Pro 版模型常驻（KEEP_MODEL），这里只清临时残渣、不删 onnx——
    删了下次启动又得等 7 秒解压，等于白干。
    """
    removed = []
    print("[LOAD] 退出清理：准备删掉解压出来的模型")
    for leftover in MODEL_DIR.glob("model.int8.onnx.*.part"):
        try:
            # 自己留下的残渣随手清；别的进程刚写出来的（一分钟内）别碰，
            # 人家可能正在解压，删了它就会在换名时报「找不到文件」
            mine = f".{os.getpid()}." in leftover.name
            if not mine and time.time() - leftover.stat().st_mtime < 60:
                continue
            leftover.unlink()
            removed.append(leftover.name)
        except OSError:
            pass

    if KEEP_MODEL:
        if verbose and removed:
            print("[清理] 清掉解压残渣：", "、".join(removed))
        print("[清理] Pro 版模型常驻，不删 onnx")
        return removed

    try:
        if not MODEL_FILE.exists():
            return removed
        if MODEL_FILE.stat().st_size != MODEL_BYTES:
            return removed  # 不是我们解出来的那份，别碰
    except OSError:
        return removed

    for _ in range(10):
        try:
            MODEL_FILE.unlink()
            removed.append(MODEL_FILE.name)
            break
        except FileNotFoundError:
            break
        except OSError:
            time.sleep(0.2)  # 还锁着，等一下再试

    if verbose and removed:
        print("[清理] 删掉解压出来的模型：", "、".join(removed))
    return removed


def wake_word():
    """唤醒词写在 config/ListenKeyWords.json 里，改文件不用改代码。"""
    try:
        text = json.loads(KEY_FILE.read_text(encoding="utf-8")).get("key", "")
    except Exception:
        return "你好极光"
    return (text or "你好极光").replace(" ", "")


def normalize(text):
    """转写结果里常带空格和标点，比对之前先抹掉。"""
    drop = " ,，。、！？!?"
    return "".join(ch for ch in str(text) if ch not in drop and not ch.isspace())


def split_command(text, key):
    """把「你好极光 今天几号」拆成唤醒词后面的部分；没叫它就返回空串。

    拆不开但确实叫了（只说了一句"你好极光"），返回 None——意思是"醒了，
    但还得再问一句"，这两种情况上层要区别对待。
    """
    clean = normalize(text)
    key = normalize(key)
    if not key or key not in clean:
        return ""
    rest = clean.split(key, 1)[1]
    return rest if len(rest) >= 2 else None


class Ear:
    """一个后台线程：开麦 → 端点检测 → 有整句就解一次 → 回调。"""

    def __init__(
        self, on_level=None, on_woke=None, on_heard=None, on_status=None, on_unclear=None
    ):
        self.on_level = on_level or (lambda v: None)
        self.on_woke = on_woke or (lambda: None)
        self.on_heard = on_heard or (lambda t: None)
        self.on_status = on_status or (lambda m: None)
        self.on_unclear = on_unclear or (lambda: None)
        self._stop = threading.Event()
        self._thread = None
        self._awake = False  # 已经叫醒、正等下一句
        self._key = wake_word()

    # ---------------- 生命周期 ----------------
    def start(self):
        if self._thread and self._thread.is_alive():
            return
        print("[VOICE] 耳朵线程启动")
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="AuroraEar", daemon=True)
        self._thread.start()

    def stop(self):
        print("[VOICE] 耳朵线程收到停止请求")
        self._stop.set()

    def expect_command(self):
        """按下唤出快捷键：下一句话直接当问题，不用再喊唤醒词。"""
        print("[VOICE] 下一次听到的话直接当问题")
        self._awake = True

    def _sync_key(self):
        """唤醒词是可改的：每解出一句就顺手看一眼文件，改了立刻生效。

        读的是 40 字节的小文件，一句一次，代价可以忽略；
        换来的是"设置里改了唤醒词不用重启主程序"。
        """
        try:
            if KEY_FILE.stat().st_mtime == getattr(self, "_key_stamp", None):
                return
            self._key_stamp = KEY_FILE.stat().st_mtime
        except OSError:
            pass
        key = wake_word()
        if key and key != self._key:
            self._key = key
            print(f"[VOICE] 唤醒词改成「{key}」")
            self._emit(self.on_status, f"唤醒词已改为「{key}」")

    def wait(self, seconds=1.0):
        """退出时等一下监听线程：它可能正卡在一次 read 里，别让它带着窗口一起死。"""
        if self._thread is not None:
            print(f"[VOICE] 等耳朵线程收手，最多 {seconds} 秒")
            self._thread.join(seconds)

    # ---------------- 回调保护 ----------------
    def _emit(self, callback, *args):
        """所有回调都从这里走。

        界面关掉之后，主窗口那个 QObject 已经没了，再 emit 会抛
        AttributeError（'AuroraEchoWindow' does not have a signal ...），
        监听线程就整个炸掉。这里接住它，顺手把线程停掉——窗口都没了，听着也没用。
        """
        try:
            callback(*args)
            return True
        except Exception as exc:
            print("[语音] 回调失效，停止监听：", exc)
            self._stop.set()
            return False

    # ---------------- 主循环 ----------------
    def _run(self):
        print("[VOICE] 耳朵开始准备模型")
        ok, why = ensure_model(lambda text: self._emit(self.on_status, text))
        if not ok:
            print(f"[ERR] 模型没准备好：{why}")
            self._emit(self.on_status, why)
            return
        try:
            import numpy as np
            import sounddevice as sd
        except Exception as exc:
            self._emit(self.on_status, f"语音依赖缺失：{exc}")
            return
        try:
            import sherpa_onnx
        except Exception as exc:
            self._emit(self.on_status, f"缺 sherpa-onnx：{exc}")
            return

        try:
            recognizer = sherpa_onnx.OfflineRecognizer.from_sense_voice(
                model=str(MODEL_FILE),
                tokens=str(TOKENS_FILE),
                num_threads=THREADS,
                use_itn=True,  # 数字、日期转成正常写法，"三十一号"→"31号"
                language="zh",
                debug=False,
            )
        except Exception as exc:
            self._emit(self.on_status, f"模型加载失败：{exc}")
            return

        self._emit(self.on_status, f"在等「{self._key}」")
        try:
            stream = sd.RawInputStream(
                samplerate=RATE, blocksize=BLOCK, dtype="int16", channels=1
            )
            stream.start()
        except Exception as exc:
            self._emit(self.on_status, f"打不开麦克风：{exc}")
            return

        pre = []  # 开口前的预录
        take = []  # 这一句
        quiet = 0
        speaking = False

        try:
            while not self._stop.is_set():
                data, _ = stream.read(BLOCK)
                raw = bytes(data)
                level = self._level(raw)
                if not self._emit(self.on_level, level):
                    break
                loud = level > self._gate

                if not speaking:
                    pre.append(raw)
                    if len(pre) > PREROLL_BLOCKS:
                        pre.pop(0)
                    if loud:
                        speaking = True
                        quiet = 0
                        take = list(pre)
                        pre = []
                    continue

                take.append(raw)
                quiet = quiet + 1 if not loud else 0
                if quiet >= SILENCE_BLOCKS or len(take) >= MAX_BLOCKS:
                    speaking = False
                    quiet = 0
                    if len(take) >= MIN_SPEECH_BLOCKS:
                        audio = np.frombuffer(b"".join(take), dtype=np.int16)
                        take = []
                        text = self._decode(recognizer, np, audio)
                        if text:
                            self._handle(text)
                        elif self._awake:
                            # 明明在等这一句，却一个字都没解出来：播一声"没听清"，把状态退回去。
                            print("[VOICE] 这一句没解出字")
                            self._awake = False
                            self._emit(self.on_unclear)
                            self._emit(self.on_status, f"在等「{self._key}」")
                    else:
                        take = []
        except Exception as exc:
            print(f"[ERR] 监听中断：{exc}")
            self._emit(self.on_status, f"监听中断：{exc}")
        finally:
            print("[VOICE] 关麦克风")
            try:
                stream.stop()
                stream.close()
            except Exception:
                pass

    # ---------------- 识别 ----------------
    @staticmethod
    def _decode(recognizer, np, audio):
        """整段丢进去解一次：SenseVoice 是非流式的，一句一解反而更快更准。"""
        samples = audio.astype(np.float32) / 32768.0
        s = recognizer.create_stream()
        s.accept_waveform(RATE, samples)
        recognizer.decode_stream(s)
        return (s.result.text or "").strip()

    def _handle(self, text):
        print(f"[VOICE] 解出：「{text}」")
        self._sync_key()  # 设置里刚换的唤醒词，下一句就认得出，不用重启
        tail = split_command(text, self._key)
        if tail is None:  # 只叫了一声，等它接着问
            self._awake = True
            self._emit(self.on_woke)
            self._emit(self.on_status, "我在听")
            return
        if tail:  # 一句话里已经带上问题了
            self._awake = False
            self._emit(self.on_woke)
            self._emit(self.on_heard, tail)
            self._emit(self.on_status, f"在等「{self._key}」")
            return
        if self._awake:  # 前一拍刚叫醒，这句就是问题
            self._awake = False
            self._emit(self.on_heard, normalize(text))
            self._emit(self.on_status, f"在等「{self._key}」")
            return
        # 没叫它，也没在等：当没听见

    # ---------------- 音量 ----------------
    _gate = 0.34  # 音量过了这条线才算开口（对应下面 _level 的刻度）

    @staticmethod
    def _rms(raw):
        """16 bit 小端 PCM 的均方根。"""
        if not raw:
            return 0
        total, count = 0, len(raw) // 2
        for i in range(0, len(raw) - 1, 2):
            sample = raw[i] | (raw[i + 1] << 8)
            if sample >= 32768:
                sample -= 65536
            total += sample * sample
        return int(math.sqrt(total / max(1, count)))

    def _level(self, raw):
        """0~1 的音量：取对数压一下，安静时贴 0，说话也不会瞬间顶满。"""
        value = self._rms(raw)
        if value <= MIN_RMS:
            return 0.0
        return min(1.0, math.log10(value / MIN_RMS) / 2.2)


if __name__ == "__main__":
    # 单独跑这个文件就是测耳朵：控制台会打印状态和转出来的字
    print("唤醒词：", wake_word())
    ear = Ear(
        on_level=lambda v: None,
        on_woke=lambda: print("\n[唤醒]"),
        on_heard=lambda t: print("[听到]", t),
        on_status=lambda m: print("[状态]", m),
    )
    ear.start()
    try:
        while True:
            input()
    except KeyboardInterrupt:
        ear.stop()

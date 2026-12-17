# assets/include

放**跟着仓库走的外部库**，免得依赖 Python 安装目录里那份。

## 里面有什么

| 文件 | 是什么 |
| --- | --- |
| `System32.py` | 自研的 Windows 原生封装库（托盘、按键、鼠标、音量、锁屏、TTS、录音那一套） |

## 为什么放这儿

以前 `System32.py` 是直接丢在 `D:\ProgramData\Python 3.13.7\Lib\` 下的，等于"这台机器上能跑，换台机器就报 `ModuleNotFoundError: System32`"。打包成 exe 的时候更麻烦：那个目录根本不会被打进去。

现在库跟着仓库走，启动时把 `assets/include` 插进 `sys.path` 最前面，`import System32` 自然就找到这份：

```python
_INCLUDE = Path(__file__).resolve().parent / "assets" / "include"
if _INCLUDE.is_dir() and str(_INCLUDE) not in sys.path:
    sys.path.insert(0, str(_INCLUDE))
```

已经在两处加了这段：`AuroraEcho.py` 顶部（主程序要托盘和音效）、`API-Engines/tools/surface.py` 顶部（表面化操控要用）。

## 它自己还依赖什么

`System32.py` 用到的都是 pip 上能装的包，**不能**一起塞进这个目录（有 `.pyd` 二进制，混进来打包会炸）：

```powershell
pip install pywin32 pygetwindow psutil playsound pygame pycaw vosk pyaudio pystray pillow comtypes numpy
```

注意 `playsound`、`pygame`、`vosk`、`pyaudio` 这几个在 3.13 上要装带预编译轮子的版本。

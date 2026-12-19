# AuroraEcho · Standard（标准版）

一个跑在 Windows 桌面的中文 AI 交互框架。它不是一个聊天窗口，而是一个常驻托盘的"语音助手本体"：喊一声就能叫出来，问题用嘴说，答案可以念出来，需要动电脑的时候还能调工具。

这个目录是**标准版**，功能最全的那一档，也是目前的主线代码。

---

## 它是什么样子的

- **无边框窗口**：出场是"淡入 + 从 96% 放大到 100%"，收起时淡回托盘，跟 Windows 原生浮层的节奏对齐。
- **托盘常驻**：右键托盘图标可以"显示 / 设置 / 查看日志"，关掉窗口只是藏起来，不是退出。
- **语音唤醒**：默认唤醒词「你好极光」，本地离线识别（sherpa-onnx），不联网也能听见你。
- **一句话问答**：说完直接把答案摆在窗口里，按设置可以自动念出来，念完自己收回去。
- **设置窗独立进程**：主窗口和设置窗分开跑，改配置不用重启主程序，主程序每 2 秒重读一次。

---

## 目录结构

```
AuroraEcho-Standard/
├─ AuroraEcho.py            主程序：窗口、托盘、唤醒、加载动画、总控
├─ AuroraEcho-Settings.py   设置窗：9 个页面，独立进程
├─ conf.py                  配置总入口：把 config/ 里的常量注入各模块
├─ params.py                早期的高级参数补丁器（保留兼容）
├─ API-Engines/
│  ├─ Ollama-ai-engine.py   本地引擎（Ollama，默认主力）
│  ├─ OpenAI / Claude / Qwen / Kimi / DeepSeek / Doubao-ai-engine.py   云端引擎
│  ├─ agent-loop.py         多轮工具调用循环
│  ├─ logbook.py            日志中枢（中英双语、按日期落盘）
│  ├─ i18n.py               界面语言 / 日志语言
│  ├─ state.py              运行期状态
│  ├─ tools/                8 个工具 + registry.py 注册表
│  ├─ voice/                listen.py 唤醒与识别、ask.py 提问、tts.py 朗读
│  └─ download-ai/          模型拉取、显存估算
├─ assets/
│  ├─ include/              自带外部库：System32.py（跟着仓库走，不依赖 Python 目录）
│  ├─ languages/            en.json / zh.json（日志 430+ 条、界面 160+ 条）
│  ├─ models/               sense-voice 语音模型（xz 分卷，首次运行在加载界面解压）
│  └─ sound/                wake.mp3 / unclear.mp3
├─ config/                  全部配置，见下
└─ logs/                    运行日志（按天一个文件，已被 .gitignore 排除）
```

---

## 环境要求

| 项目 | 要求 |
| --- | --- |
| 系统 | Windows 10 / 11（用到了注册表自启、winsound、ctypes 桌面 API） |
| Python | 3.13（开发环境 3.13.7） |
| 本地模型 | Ollama 跑在 `127.0.0.1:11434`，默认指向一个 qwen3 8B 量化模型（在 `config/params.json` 的 `ollama` 节改） |
| 依赖库 | `PyQt6`、`ollama`、`edge-tts`、`sherpa-onnx`、`sounddevice`、`numpy`、`beautifulsoup4`、`pyperclip`、`termcolor` |
| 自研库 | `System32.py`，已放进 `assets/include/`，启动时自动加进 `sys.path` |

```powershell
pip install PyQt6 ollama edge-tts sherpa-onnx sounddevice numpy beautifulsoup4 pyperclip termcolor
```

语音模型不进 Git（单个 onnx 有 228MB，超 GitHub 上限），仓库里放的是 `model.int8.onnx.xz.001` 起的若干卷（每卷 48MB），首次启动会在加载界面的「正在加载」那行字上显示解压进度，边解边拼合。标准版只有识别模型，朗读走 Edge，不需要额外下载。

---

## 运行

```powershell
cd AuroraEcho-Standard
python AuroraEcho.py
```

想直接调设置窗：

```powershell
python AuroraEcho-Settings.py
```

程序是先起一个加载动画（左边"正在加载"、右边 Steam 式环形进度），加载完把托盘、语音、模型预热都挂好，再淡出藏进托盘，等唤醒词或快捷键叫它。

---

## 配置：全部住在 `config/`

代码里不留任何默认值，**能调的都在 JSON 里**，改完重启（或等 2 秒热重载）即可。

| 文件 | 装什么 |
| --- | --- |
| `config/params.json` | 24 节、220+ 条常量：窗口尺寸与动画时序、字号、颜色、各引擎的 `MODEL` / `BASE_URL`、8 个工具的名称与权限、语音识别帧参数、TTS 音色表、日志模块参数 |
| `config/settings.defaults.json` | 用户设置的 63 项默认值，主程序和设置窗共用同一份 |
| `config/options.json` | 所有下拉选项：主题、AI 引擎清单、推理深度六档、导航、朗读引擎、Edge 音色 |
| `config/startup/AuroraEcho.json` | 用户实际保存的设置；标准版不再有界面改常量，那部分直接编辑 `config/params.json` |
| `config/ListenKeyWords.json` | 唤醒词与识别关键词 |

读取方式是每个模块顶上的一句：

```python
import conf
conf.apply(globals(), "AuroraEcho")   # 把这一节的常量注入模块全局
```

之后代码里照旧用 `WINDOW_WIDTH` 这类名字，只是值来自 `config/params.json`。

**标准版没有"高级操作页"**：那一页的四个开关、三个下拉和 200 多行常量表整页砍掉了（要那些就去用 Pro 版）。常量照样在 `config/params.json` 里，只是标准版不给界面入口，改的话直接编辑 JSON。

---

## AI 引擎

设置 → AI 引擎里选，一共八档：

- **Ollama（离线）**：本机跑，默认主力。启动时会探测模型能力（`completion` / `tools` / `thinking`），不支持的模型不会硬塞 thinking 参数；流式请求撞上 400 会自动去掉参数重发一次。
- **OpenAI / Claude / Qwen / Kimi / DeepSeek / 豆包**：填 Key 走云端，接口地址与模型名都在 `config/params.json` 对应那一节。
- **自定义**：自己填 `BASE_URL` + `MODEL`，兼容 OpenAI 格式的服务都能接。

### 推理深度六档

极低 / 低 / 普通 / 高 / 极高 / 情感。"情感"这一档是专门写的提示词，让它先共情再回答，语气更有人味、语速更自然。

---

## 工具（会真的动你的电脑）

`API-Engines/tools/` 下 8 个，全部要过权限开关，默认只开不动机器的那些：

| 工具 | 做什么 | 默认 |
| --- | --- | --- |
| `web-search` | 联网搜索 | 开 |
| `web-page` | 打开网页读正文 | 开 |
| `read-file` | 读本地文件 | 开 |
| `clipboard` | 读写剪贴板 | 开 |
| `get_screen` | 截屏存成 PNG（`assets/screenshots/`）；配了看图的模型会直接看到画面 | 开 |
| `write-file` | 写本地文件（会覆盖你的文件） | 关 |
| `run-command` | 执行命令 | 关 |
| `surface` | 表面化操控（直接操作桌面） | 关 |

权限在设置 → 权限页逐项拨，写进 `config/startup/AuroraEcho.json` 的 `perm *` 键。

---

## 语音

- **听**：`voice/listen.py`，sherpa-onnx + sense-voice 模型，采样率 16k、每块 3200 帧、2 线程，靠 RMS 和静音块数判停。全程离线。
- **说**：`voice/tts.py`，标准版只留一套**在线**嗓子：
  - **Edge TTS**：微软在线神经音色，默认 `zh-CN-XiaoxiaoNeural`（晓晓），温柔亲和那一档最像"曼波"；必须联网。
  - 断网、没装 `edge-tts`、503 限流时，自动落到 Windows 的 `System.Speech` 顶着念（机械但一定在）。

标准版**不带本地模型、也不提供"本地离线"这个选项**：piper 小丫那一套（20MB）只放在 Pro 版里。

**逐句流水线**：回答按标点切成短句（单句上限 48 字），一句合成好就先播，后面边播边合成。整段一起合成时几百字要等好几秒才有声音，拆开之后第一句就能开口。

**回答长度卡死在 80 字**：标准版的系统提示里写明"80 字以内"，回来的答案超过上限会被直接截断加省略号；单次提问最多等 **10 秒**，超时就报"超时没回话"。

念之前会把 Markdown 符号、代码块、链接摘掉，不然"星号星号"也会被读出来。

念之前会把 Markdown 符号、代码块、链接摘掉，不然"星号星号"也会被读出来。

---

## 日志

一眼能认出来的格式，仿 Minecraft：

```
[21:39:05] [Load/ING] loader started: unpack the voice model, then tray and warm-up
[21:39:05] [Load/ED] model already on disk, using it
[21:39:09] [Window/ING] progress ring finished
```

`[时间] [模块/进行中|已完成] 说明`。**界面语言和日志语言是两套**，都能在中英之间切，日志默认英文，映射表在 `assets/languages/en.json` / `zh.json`。

- 日志默认**不开**：想看落盘的日志，把 `config/startup/AuroraEcho.json` 里的 `debug log` 改成 `true`（写到 `logs/AuroraEcho-年-月-日.log`）。标准版界面上没有这个开关，Pro 版在高级操作页里点。
- 开着的时候，设置 → 更新与传递优化页会多出一个「查看日志」按钮，点开是逐条从左侧滑入的全量日志。

---

## 设置窗的八个页面

启动 · 动画 · AI 引擎 · 权限 · 唤出 · 外观 · 关于 · 更新与传递优化

（标准版删掉了「高级操作」那一页——四个开关、三个下拉、常量表全不在界面里。）

有意思的几项：

- **启动**：跟着系统开机自启（写当前用户注册表）、启动时是否直接开设置窗、是否预热模型。
- **动画**：一个总开关管住十几条细分动画（窗口渐变、进度环、选项滑动、页面切换、标题、连接、唤醒…），想省性能就全关。
- **外观**：默认 / 桃花 / 波浪 / 自定义 MP4 四种主题，背景可以换成自己的视频。
- **唤出**：改唤醒词、绑全局快捷键、选唤醒音效。
- **两种叫法不一样**：按快捷键叫出来，窗口钉在桌面上，答完也不收（方便看着打字、看长答案）；喊唤醒词叫出来，答完照旧自动收起。收起以后重新决定，下次按什么方式叫就按哪种走。

---

## 版本矩阵

本仓库按档位分目录，代码互不影响：

| 目录 | 定位 |
| --- | --- |
| `AuroraEcho-Standard` | 标准版，功能最全，当前主线（就是这里） |
| `AuroraEcho-Pro` | 专业版 |
| `AuroraEcho-Ultra` | 旗舰版 |
| `AuroraEcho-Mini` | 最小版，只保留核心问答 |

除了 Standard，其余几档还是空目录，等着往里搬代码。

---

## 许可

见 `LICENSE`。

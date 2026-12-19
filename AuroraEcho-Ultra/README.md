# AuroraEcho · Ultra（旗舰版）

一个跑在 Windows 桌面的中文 AI 交互框架。它不是一个聊天窗口，而是一个常驻托盘的"语音助手本体"：喊一声就能叫出来，问题用嘴说，答案可以念出来，需要动电脑的时候还能调工具。

这个目录是**旗舰版**：功能最全、外观最放开的那一档。Pro 有的这里全有，另外窗口背景可以换成渐变 / 纯色 / 图片 / 透明 / 毛玻璃五种，模型商店一次摆 26 个（对话、推理、代码、看图、向量都有），点一下就能下。

---

## 它是什么样子的

- **无边框窗口**：出场是"淡入 + 从 96% 放大到 100%"，收起时淡回托盘，跟 Windows 原生浮层的节奏对齐。
- **托盘常驻**：右键托盘图标可以"显示 / 设置 / 查看日志"，关掉窗口只是藏起来，不是退出。
- **语音唤醒**：默认唤醒词「你好极光」，本地离线识别（sherpa-onnx），不联网也能听见你。
- **一句话问答**：说完直接把答案摆在窗口里，按设置可以自动念出来，念完自己收回去；回答超过 180 字会展开成整屏看板：先淡到 0.5 透明，再从屏幕正中用 560ms 的 InOutQuint 曲线长到整屏（整段 960ms 跑完，全程不超 1 秒），中间圆角一路推平；到位后透明度回到 1.0。看板里的正文栏吃满整屏——左右各留 64px、离标题 22px、离按钮 22px，按钮再离底边 36px，想改这几个数就动 `BOARD_SIDE_MS` / `BOARD_GAP_MS` / `BOARD_BOTTOM_MS`，想收窄正文栏就把 `BOARD_TEXT_MAX_W` 从 0 填成像素值。看板开着时窗口钉死在整屏位置，鼠标拖不动，挪了也会立刻拉回来。右上 ✕ 只停思考/录音，不关程序。小窗和大看板里的答案都能滚：小窗那块会自己长高到 `ANSWER_MAX_H`（默认 170px）就停住、出滚动条，字号在「外观 → 小窗答案字号 / 看板正文字号」里 8~28pt 随便调，改完主窗口两秒内自己跟上，不用重启。
- **设置窗独立进程**：主窗口和设置窗分开跑，改配置不用重启主程序，主程序每 2 秒重读一次。

### Ultra 独有的

- **窗口背景五种**（「外观 → 窗口背景」，五张卡片直接点）：
  - 渐变：内置深蓝渐变加左上一点极光，默认就是它；
  - 纯色：纯色打底，右边五个色板换色，最省显卡；
  - 图片：自己的图铺满窗口，等比放大居中裁切，配「背景暗度」压到字看得清；
  - 透明：只留一层可调暗底，文字直接浮在桌面上；
  - 毛玻璃：走 Windows 亚克力（`SetWindowCompositionAttribute`），背后的东西糊一层。
  - 「背景暗度」只对图片 / 透明 / 毛玻璃有效，0~90 调，0% 就是纸一样透。
- **模型商店 26 个**：「AI 引擎 → 模型商店」，一屏露 8 行，滚轮往下翻；装不下的标"显存不足"，有显存就标"下载"，下完标"已安装"。
- **模型全部预解压**：`assets/models/` 里没有任何压缩包，启动不解压、直接加载——和 Pro 一致，解压那一步只在标准版保留。

---

## 目录结构

```
AuroraEcho-Ultra/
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
│  ├─ models/               语音识别 + 朗读模型（全部解开常驻）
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

---

## 模型：Pro 版全部摊开，零解压

Pro 版不走"仓库里放分卷、启动现解"那套（那是标准版为了控制仓库体积做的取舍）。这里所有模型都是**解开的状态常驻磁盘**，启动只做一次大小校验，花的是加载时间，没有解压时间：

| 模型 | 位置 | 大小 | 启动时 |
| --- | --- | --- | --- |
| 语音识别 `sense-voice` | `assets/models/sherpa-onnx-sense-voice-…/model.int8.onnx` | 228 MB | 校验 239,233,841 字节，直接内存映射 |
| 朗读 `piper`（本地唯一嗓子） | `assets/models/vits-piper-zh_CN-xiao_ya-medium-int8/` | 20 MB | 用到才装 |

实测加载线程 **0.9 秒**跑完（解压那 7 秒在 Pro 里没有），退出也不删模型——删了下次又得等，跟 Pro 的定位相反。识别用的 onnx 在 `.gitignore` 里，所以 Pro 这套不适合直接推 GitHub（228 MB 超单文件上限），要上传请用标准版。

kokoro 那套 154 MB 已经整包删掉，理由只有一个：太大。本地离线现在只剩 piper 小丫，音色和 Edge 晓晓不一样，想要晓晓就联网。

`listen.py` 里 `KEEP_MODEL = True` 就是这个开关：标准版那份是 `False`，退出即删、启动现解。

---

## 运行

```powershell
cd AuroraEcho-Pro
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
| `config/params.json` | 二十多节、220+ 条常量：窗口尺寸与动画时序、字号、颜色、各引擎的 `MODEL` / `BASE_URL`、8 个工具的名称与权限、语音识别帧参数、TTS 音色表、日志模块参数 |
| `config/settings.defaults.json` | 用户设置的 63 项默认值，主程序和设置窗共用同一份 |
| `config/options.json` | 所有下拉选项：主题、AI 引擎清单、推理深度六档、导航、朗读引擎、Edge 音色、本地女声 |
| `config/startup/AuroraEcho.json` | 用户实际保存的设置；其中 `"params"` 是高级操作页改过的那几个常量 |
| `config/ListenKeyWords.json` | 唤醒词与识别关键词 |

读取方式是每个模块顶上的一句：

```python
import conf
conf.apply(globals(), "AuroraEcho")   # 把这一节的常量注入模块全局
```

之后代码里照旧用 `WINDOW_WIDTH` 这类名字，只是值来自 `config/params.json`。

**高级操作页**那张常量表直接遍历 `config/params.json`，列了 200 多行，来源一列显示节名（`AuroraEcho` / `Settings` / `ollama` / `tool-web-search` …）。改哪个就是改那份 JSON，改完写进用户设置的 `params` 覆盖表，只影响运行期。

---

## AI 引擎

设置 → AI 引擎里选，一共八档：

- **Ollama（离线）**：本机跑，默认主力。启动时会探测模型能力（`completion` / `tools` / `thinking`），不支持的模型不会硬塞 thinking 参数；流式请求撞上 400 会自动去掉参数重发一次。
- **OpenAI / Claude / Qwen / Kimi / DeepSeek / 豆包**：填 Key 走云端，接口地址与模型名都在 `config/params.json` 对应那一节。
- **自定义**：自己填 `BASE_URL` + `MODEL`，兼容 OpenAI 格式的服务都能接。

### 推理深度六档

极低 / 低 / 普通 / 高 / 极高 / 情感。这六档**全靠提示词**：极低是明令"不准思考、直接给结论"，极高是"重度推演、先算清楚再答"（所以慢），情感那一档先共情再回答，语气更有人味。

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
- **说**：`voice/tts.py`，四套嗓子在设置 → 高级操作里选：
  - **系统自带**：Windows `System.Speech`，离线、零依赖，声音偏机械但稳；
  - **Edge TTS**：微软在线神经音色，默认 `zh-CN-XiaoxiaoNeural`（晓晓），温柔亲和那一档最像"曼波"；
  - **本地离线**：`assets/models/vits-piper-zh_CN-xiao_ya-medium-int8/`（20MB，sherpa-onnx 的 vits），只有小丫一个嗓子，22kHz，一句 20 字大约 1.3 秒合成，断网也能念；
  - **关闭**：只摆字不念。

Edge 合成失败（断网、没装 `edge-tts`、503 限流）会自动降级到本地 piper 小丫，再不行才落到系统嗓子。

**默认就是云端晓晓**（`tts engine = Edge TTS`、`tts voice = zh-CN-XiaoxiaoNeural`），因为这档音色离线拿不到，微软也没公开过模型。

**逐句流水线**：回答按标点切成短句（单句上限 48 字），一句合成好就先播，后面边播边合成。整段一起合成时几百字要等好几秒才有声音，拆开之后第一句就能开口；启动 5 秒后还会在后台把本地模型预热一次。

**速度参考**（同一句 20 字）：piper 小丫合成约 1.3 秒（首次含加载 1.5 秒）/ 音频 4.3 秒；Edge 晓晓约 2.4 秒但更自然。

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

- 日志默认**不开**：设置 → 高级操作里那个「调试日志」打开才落盘，写到 `logs/AuroraEcho-年-月-日.log`。
- 开着的时候，设置 → 更新与传递优化页会多出一个「查看日志」按钮，点开是逐条从左侧滑入的全量日志。
- 想调日志语言，同一个高级操作页里选。

---

## 设置窗的九个页面

启动 · 动画 · AI 引擎 · 权限 · 高级操作 · 唤出 · 外观 · 关于 · 更新与传递优化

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
| `AuroraEcho-Pro` | 专业版，功能最全（就是这里） |
| `AuroraEcho-Standard` | 标准版，精简 + 功能平衡：只走 Edge TTS、回答压到 80 字以内、超时 10 秒、没有高级操作页 |
| `AuroraEcho-Mini` | 最小版，只保留核心问答 |
| `AuroraEcho-Ultra` | 旗舰版，暂时空着 |

---

## 许可

见 `LICENSE`。

# AuroraEcho · Mini（最小版）

只保留 AI 的那一档：喊一声「你好极光」，或者按一下快捷键，把话说出来，它答。就这些。

没有开场动画、没有进度环、没有主题、没有工具、没有权限面板、没有日志查看器。整个程序两个文件：主程序 575 行、设置窗 123 行。

## 跑起来

```powershell
cd AuroraEcho-Mini
python AuroraEcho.py
```

设置窗：

```powershell
python settings.py
```

## 依赖

```powershell
pip install PyQt6 numpy sounddevice sherpa-onnx
```

不需要 `ollama` 这个 Python 包——本地引擎直接走 HTTP，云端接口也是 HTTP，省掉一层 SDK。

## 语音模型

优先用 `AuroraEcho-Mini/assets/models/` 下那份；没有就自动借 `../AuroraEcho-Standard/assets/models/` 那份（只读，不复制）。标准版的 `model.int8.onnx` 要是也被清掉了，会在那边按分卷重新解压。

## 怎么用

| 动作 | 结果 |
| --- | --- |
| 说「你好极光」 | 窗口弹出来，等你说问题 |
| 说「你好极光 今天几号」 | 一句话里带问题，直接答 |
| 按 `Ctrl+Alt+Space` | 弹窗，下一句直接当问题 |
| 打字 + 回车 | 也能问 |
| `Esc` | 收起窗口（托盘还在） |
| 托盘右键 | 说话 / 设置 / 退出 |

## 设置里只有四个东西

唤醒词、快捷键、引擎与模型、接口地址（API Key 走云端时才填）。

改完存进 `config/mini.json`，主程序两秒后自动重读，不用重启。

- 本地：`provider = ollama`，接口地址填 `http://127.0.0.1:11434`
- 云端：`provider = api`，接口地址填到 `/v1` 那一层，例如 `https://api.openai.com/v1`

## 和标准版的差别

| | Mini | Standard |
| --- | --- | --- |
| 代码量 | 两个文件 ≈ 700 行 | 主程序 2200+ 行 + 设置窗 3700+ 行 |
| 界面 | 一个框 | 加载动画、进度环、九页设置、四种主题 |
| 唤醒 / 快捷键 | 有 | 有 |
| 朗读 | 无 | 系统 TTS / Edge TTS |
| 工具调用 | 无 | 7 个（搜网页、读写文件、执行命令…） |
| 多引擎 | 本地 + OpenAI 格式 | 八个引擎 |
| 日志 | 控制台几行 | 双语、落盘、可查看 |

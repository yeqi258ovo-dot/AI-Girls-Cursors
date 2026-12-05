# AI娘鼠标指针

Gemini、GPT、Claude、DeepSeek、Grok 的 Windows 动态鼠标指针合集。五套均为 **64 × 64 像素**，每套覆盖 17 种系统状态，包括常规选择、文本、链接、后台运行、忙碌等待和窗口缩放。

Byumo 的原版围绕 Gemini 制作。本合集保留了其中 17 款 Windows 系统指针的原动画和点击位置，另为 GPT、Claude、DeepSeek、Grok 绘制同系列指针。五个角色共用一个选择器。[Byumo 原版 v1.0.0](https://github.com/Byumo/Gemini-Pixel-Cursors/releases/tag/v1.0.0)

## 下载与使用

1. 下载并完整解压 [AI-Girls-Cursors-v0.2.0-Windows-64px.zip](https://github.com/yeqi258ovo-dot/AI-Girls-Cursors/releases/download/v0.2.0/AI-Girls-Cursors-v0.2.0-Windows-64px.zip)。
2. 双击 `AICharacterCursors.exe`，将它和 `cursors` 文件夹放在同一层。选择角色后，把鼠标移入预览框即可试用。「第三格预览」可以逐项查看全部 17 种状态。
3. 点「应用指针」即可切换。关闭窗口后仍然生效。第一次应用会自动备份当前指针，以后点「还原原指针」可恢复到首次应用之前。

成品可离线运行，无须安装 Python。解压包里的 `预览.html` 可在浏览器中对照深色和浅色背景。游戏或软件自行绘制的鼠标指针由该应用控制。

## 从源码构建

在 Windows 上使用 Python 3.12 和 .NET Framework 自带的 C# 编译器。在仓库根目录打开 PowerShell，依次运行以下命令。构建脚本会生成指针，验证格式和点击位置，并核对 Gemini 原始文件的 SHA-256。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe prepare_assets.py
.\.venv\Scripts\python.exe build_cursors.py
.\.venv\Scripts\python.exe verify_cursors.py
.\.venv\Scripts\python.exe generate_preview.py
.\build.ps1 -CheckPreviews
```

运行生成的 `output\AICharacterCursors.exe`。构建自检在临时目录和模拟设置中测试切换、回滚和还原；预览检查会打开测试窗口、遍历五套指针并自动关闭。

## 致谢与授权

- **Byumo** 制作了原版 Gemini 像素指针。其参考图来自 **lmy414/ai-chan-sheets**，Gemini 的原始角色设定来自 **ZipZipPipe（胖次狐）**。[Gemini 原项目](https://github.com/Byumo/Gemini-Pixel-Cursors) · [AI 娘设定图集](https://github.com/lmy414/ai-chan-sheets)
- 四套新增指针参考 **CrossPet** 的角色立绘，重新制作图集、状态标记与动画。GPT 白龙和 Grok 哥特小恶魔参考 ZipZipPipe 的设定；DeepSeek 的原型「溟月」出自**上善无形**，深蓝鲸鱼女仆设定出自 ZipZipPipe。Claude 采用社区橘发、花饰与书本的形象。[CrossPet](https://github.com/lokicorvus/crosspet) · [CrossPet 美术与原作者署名](LICENSE-CrossPet-Art.md)

新增程序和脚本采用 MIT 许可，衍生美术按 CC BY-NC-SA 4.0 署名、非商业、相同方式共享。Gemini 原作者说明中限定个人非商业桌面定制，请随素材保留原声明。本项目为非官方同人作品。[授权总说明](LICENSE) · [完整署名](ATTRIBUTION.txt) · [Gemini 原版许可](LICENSE-Byumo.txt)

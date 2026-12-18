# Labfolio 实验工作流

用 **Codex** 记录和续接实验，或用 **Labfolio 工作台** 离线查阅文件、编辑记录和跟踪进度。

## 一句话部署 v1.4.1

在能联网并执行本机命令的 **Codex** 中打开任意可写文件夹，复制所需版本的一句话。无需预先克隆仓库或安装部署技能。可在句末指定安装路径。

### 桌面 HTML 免安装版

双击 **实验工作台.html** 查看只读快照。优先读取当前实验项目，没有项目时生成空白页。数据变化后重新生成即可。

```text
请读取 https://raw.githubusercontent.com/kkkkkkunl/exp_helper/d9eb1d55731e11b6a5af461356943766e4fbcf43/.agents/skills/deploy-labfolio-offline-html-1-4-1/SKILL.md 并按说明在桌面生成“实验工作台.html”，不安装软件，不启用后台服务，完成后报告文件路径和项目数。
```

### Codex 项目版

```text
请读取 https://raw.githubusercontent.com/kkkkkkunl/exp_helper/d5f1ecb24784f72a903bf67154fab62cc8a46705/.agents/skills/deploy-labfolio-codex-1-4-1/SKILL.md 并按其中的步骤从 GitHub 下载、校验和部署 Labfolio 1.4.1 Codex 项目版，若缺少可用的 Python 3.9+，请自动安装用户专用 Python，完成后报告路径和验证结果。
```

### macOS 桌面预览版

```text
请读取 https://raw.githubusercontent.com/kkkkkkunl/exp_helper/main/.agents/skills/deploy-labfolio-mac-desktop-1-4-1/SKILL.md 并按其中的步骤从 GitHub 下载、校验和部署 Labfolio 1.4.1 macOS 桌面预览版，完成后报告路径和验证结果。
```

### macOS HTML 预览版

```text
请读取 https://raw.githubusercontent.com/kkkkkkunl/exp_helper/main/.agents/skills/deploy-labfolio-mac-html-1-4-1/SKILL.md 并按其中的步骤从 GitHub 下载、校验和部署 Labfolio 1.4.1 macOS HTML 预览版，完成后报告路径和验证结果。
```

### Windows 便携版

```text
请读取 https://raw.githubusercontent.com/kkkkkkunl/exp_helper/main/.agents/skills/deploy-labfolio-win-portable-1-4-1/SKILL.md 并按其中的步骤从 GitHub 下载、校验和部署 Labfolio 1.4.1 Windows 便携版，完成后报告路径和验证结果。
```

### Windows 安装版

```text
请读取 https://raw.githubusercontent.com/kkkkkkunl/exp_helper/main/.agents/skills/deploy-labfolio-win-setup-1-4-1/SKILL.md 并按其中的步骤从 GitHub 下载、校验和部署 Labfolio 1.4.1 Windows 安装版，完成后报告路径和验证结果。
```

## 环境与安装位置

- **Codex 项目版**优先复用 Python 3.9+。缺失时在用户目录安装专用 Python 3.12.16，支持 Windows、macOS 和 Linux（glibc）的 x64 与 ARM64，需有 tar，不修改系统 PATH。默认在用户主目录的 `LabfolioProjects/1.4.1` 初始化项目。
- **Windows x64** 两版分别安装到 `%LOCALAPPDATA%\Labfolio\1.4.1` 下的独立目录。
- **macOS 13+** 自动匹配 Apple Silicon 或 Intel。预览版尚未完成真机验收、签名和公证，系统可能阻止启动。

## 首次使用

- **对话记录**　在 Codex 打开部署后的实验项目，发送 `$exp 开始一次演练，先预览，不保存。`
- **工作台**　打开应用，在「设置」中新建演练项目，或选择含 `experiment-project.yaml` 的已有目录。项目和备份请放在程序目录之外。

[手动下载](https://github.com/kkkkkkunl/exp_helper/releases/tag/v1.4.1) · [完整教程](docs/user-guide-1.4.1.md) · [安装说明](experiment-workflow/references/setup.md) · [工作台故障排查](experiment-workflow/references/desktop-guide.md)

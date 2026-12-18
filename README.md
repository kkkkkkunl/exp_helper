# Labfolio 实验工作流

用 **Codex** 记录和续接实验，或用 **Labfolio 工作台** 离线查阅文件、编辑记录和跟踪进度。

## 一句话部署 v1.4.1

在 Codex 中打开**包含下列技能的仓库根目录**，复制对应的一句话。需要指定位置时，在句末补充目标绝对路径。

| 版本 | 发送给 Codex |
| --- | --- |
| [**Codex 项目版**](.agents/skills/deploy-labfolio-codex-1-4-1/SKILL.md) | `$deploy-labfolio-codex-1-4-1 请在本机部署 Labfolio Codex 项目版。` |
| [**Windows 安装版**](.agents/skills/deploy-labfolio-win-setup-1-4-1/SKILL.md) | `$deploy-labfolio-win-setup-1-4-1 请在本机部署 Labfolio Windows 安装版。` |
| [**Windows 便携版**](.agents/skills/deploy-labfolio-win-portable-1-4-1/SKILL.md) | `$deploy-labfolio-win-portable-1-4-1 请在本机部署 Labfolio Windows 便携版。` |
| [**macOS 桌面预览版**](.agents/skills/deploy-labfolio-mac-desktop-1-4-1/SKILL.md) | `$deploy-labfolio-mac-desktop-1-4-1 请在本机部署 Labfolio macOS 桌面预览版。` |
| [**macOS HTML 预览版**](.agents/skills/deploy-labfolio-mac-html-1-4-1/SKILL.md) | `$deploy-labfolio-mac-html-1-4-1 请在本机部署 Labfolio macOS HTML 预览版。` |

- **Codex 项目版**需要 Git 和 Python 3.9+，默认在用户主目录的 `LabfolioProjects/1.4.1` 初始化项目。
- **Windows x64** 两版分别安装到 `%LOCALAPPDATA%\Labfolio\1.4.1` 下的独立目录。
- **macOS 13+** 自动匹配 Apple Silicon 或 Intel。预览版尚未完成真机验收、签名和公证，系统可能阻止启动。

## 首次使用

- **对话记录**　在 Codex 打开部署后的实验项目，发送 `$exp 开始一次演练，先预览，不保存。`
- **工作台**　打开应用，在「设置」中新建演练项目，或选择含 `experiment-project.yaml` 的已有目录。项目和备份请放在程序目录之外。

[手动下载](https://github.com/kkkkkkunl/exp_helper/releases/tag/v1.4.1) · [完整教程](docs/user-guide-1.4.1.md) · [安装说明](experiment-workflow/references/setup.md) · [工作台故障排查](experiment-workflow/references/desktop-guide.md)

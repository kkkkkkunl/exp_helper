# Labfolio 实验工作流

用 **AI 助手** 记录和续接实验，或用 **Labfolio 工作台** 离线查阅文件、编辑记录和跟踪进度。

## 一句话部署 v1.4.1

在能联网并执行本机命令的 **Codex、Claude Code 或 Cursor** 中打开目标项目，复制对应指令。无需预先克隆仓库。所有版本均下载 **exp、experiment-workflow、expmodel**，只安装到当前 Agent 的项目目录，不写入全局技能目录。

| Agent | 项目内安装位置 |
| --- | --- |
| Codex | `.agents/skills/` |
| Claude Code | `.claude/skills/` |
| Cursor | `.cursor/skills/` |

同版技能可复用，已有内容冲突时保留原件。安装后重新打开项目检查入口。新建实验项目并初始化配置请选对话项目版。

### 桌面 HTML 版（免装应用）

双击 **实验工作台.html** 查看只读快照。优先读取当前实验项目，没有项目时生成空白页。数据变化后重新生成即可。

```text
请读取 https://raw.githubusercontent.com/kkkkkkunl/exp_helper/f866ae87fae54672573ab15f5983503b43fcee42/.agents/skills/deploy-labfolio-offline-html-1-4-1/SKILL.md 并按说明在桌面生成“实验工作台.html”，不安装桌面应用，不启用后台服务，同时仅在当前 Agent 的项目内安装配套技能，完成后报告文件路径和项目数。
```

### 对话项目版

```text
请读取 https://raw.githubusercontent.com/kkkkkkunl/exp_helper/f866ae87fae54672573ab15f5983503b43fcee42/.agents/skills/deploy-labfolio-codex-1-4-1/SKILL.md 并按其中的步骤从 GitHub 下载、校验和部署 Labfolio 1.4.1 对话项目版，若缺少可用的 Python 3.9+，请自动安装用户专用 Python，同时仅在当前 Agent 的项目内安装配套技能，完成后报告路径和验证结果。
```

### macOS 桌面预览版

```text
请读取 https://raw.githubusercontent.com/kkkkkkunl/exp_helper/f866ae87fae54672573ab15f5983503b43fcee42/.agents/skills/deploy-labfolio-mac-desktop-1-4-1/SKILL.md 并按其中的步骤从 GitHub 下载、校验和部署 Labfolio 1.4.1 macOS 桌面预览版，同时仅在当前 Agent 的项目内安装配套技能，完成后报告路径和验证结果。
```

### macOS HTML 预览版

```text
请读取 https://raw.githubusercontent.com/kkkkkkunl/exp_helper/f866ae87fae54672573ab15f5983503b43fcee42/.agents/skills/deploy-labfolio-mac-html-1-4-1/SKILL.md 并按其中的步骤从 GitHub 下载、校验和部署 Labfolio 1.4.1 macOS HTML 预览版，同时仅在当前 Agent 的项目内安装配套技能，完成后报告路径和验证结果。
```

### Windows 便携版

```text
请读取 https://raw.githubusercontent.com/kkkkkkunl/exp_helper/f866ae87fae54672573ab15f5983503b43fcee42/.agents/skills/deploy-labfolio-win-portable-1-4-1/SKILL.md 并按其中的步骤从 GitHub 下载、校验和部署 Labfolio 1.4.1 Windows 便携版，同时仅在当前 Agent 的项目内安装配套技能，完成后报告路径和验证结果。
```

### Windows 安装版

```text
请读取 https://raw.githubusercontent.com/kkkkkkunl/exp_helper/f866ae87fae54672573ab15f5983503b43fcee42/.agents/skills/deploy-labfolio-win-setup-1-4-1/SKILL.md 并按其中的步骤从 GitHub 下载、校验和部署 Labfolio 1.4.1 Windows 安装版，同时仅在当前 Agent 的项目内安装配套技能，完成后报告路径和验证结果。
```

## 环境与安装位置

- **对话项目版**优先复用 Python 3.9+。缺失时在用户目录安装专用 Python 3.12.16，支持 Windows、macOS 和 Linux（glibc）的 x64 与 ARM64，需有 tar，不修改系统 PATH。在当前项目根目录初始化实验配置。
- **Windows x64** 两版分别安装到 `%LOCALAPPDATA%\Labfolio\1.4.1` 下的独立目录。
- **macOS 13+** 自动匹配 Apple Silicon 或 Intel。预览版尚未完成真机验收、签名和公证，系统可能阻止启动。

## 首次使用

- **对话记录**　在当前 Agent 中重新打开实验项目，选择 `exp`。例如在 Codex 中发送 `$exp 开始一次演练，先预览，不保存。`
- **工作台**　打开应用，在「设置」中打开同一项目。若尚未初始化，可先在空目录创建实验项目，再在该目录运行部署指令。项目和备份请放在程序目录之外。

[手动下载](https://github.com/kkkkkkunl/exp_helper/releases/tag/v1.4.1) · [完整教程](docs/user-guide-1.4.1.md) · [安装说明](experiment-workflow/references/setup.md) · [工作台故障排查](experiment-workflow/references/desktop-guide.md)

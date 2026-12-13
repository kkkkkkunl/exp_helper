# Labfolio 1.3.0 实验工作流

**桌面工作台**适合直接阅读、编辑记录和查看日历。**Codex 对话模式**适合逐步报告操作、预览记录和跨天续接。两种模式可单独使用，也可打开同一个项目。切换前先保存并刷新，避免两处同时修改同一份原件。

## 模式一　桌面工作台

### 快速安装

在 **Windows x64** 上任选一个 [正式发行包](https://github.com/kkkkkkunl/exp_helper/releases/tag/v1.3.0)。程序自带 Python 运行环境，离线编辑无需配置模型。

- **固定电脑**可下载 [安装版 EXE](https://github.com/kkkkkkunl/exp_helper/releases/download/v1.3.0/ExperimentDesk-setup.exe)，运行安装程序，选择上级目录，再从桌面快捷方式启动。
- **免安装使用**可下载 [便携版 ZIP](https://github.com/kkkkkkunl/exp_helper/releases/download/v1.3.0/ExperimentDesk-portable.zip)，完整解压到独立目录，运行 `ExperimentDesk.exe`。请勿直接在压缩包内运行。

### 第一次使用

1. **选项目**。在设置中选择“新建项目”，或打开含 `experiment-project.yaml` 的文件夹。将项目数据放在程序目录之外。
2. **做一次演练**。在高级工具中新建实验，填写目的“核对模拟样品 A 和 B 的标签”。录入实际完成的第一步，预览并确认保存，记下实验编号。
3. **找回记录**。从实验列表打开刚才的记录，切换阅读、实时预览编辑和源码视图。修改一行后保存，重新打开核对原件。勾选“重要”便于后续查找。
4. **安排下一步**。在日历中为复核交接表安排时间。执行后再勾选该步骤。整次实验结束时，核对结果和附件后再勾选实验“完成”。

使用桌面上的 **实验工作台.html** 时，首次连接需核对浏览器与本机窗口的配对码。仅显示摘要时，请按[连接与恢复说明](experiment-workflow/references/desktop-guide.md)重新连接。

## 模式二　Codex 对话

### 快速安装

准备 **Codex**、**Git** 和带有 `py` 启动器的 **Python 3.9**。以下 PowerShell 命令在新目录中获取 **v1.3.0**。请将项目路径改为实际位置。已有此版本源码时，直接进入源码根目录，从设置项目路径开始执行。

```powershell
git clone --branch v1.3.0 --single-branch https://github.com/kkkkkkunl/exp_helper.git exp_helper-1.3.0
Set-Location exp_helper-1.3.0
$experimentProject = 'D:/lab/labfolio-demo'
New-Item -ItemType Directory -Force -Path $experimentProject | Out-Null
py -3.9 -B experiment-workflow/scripts/install.py --project $experimentProject --host-only
py -3.9 -B experiment-workflow/scripts/install.py --project $experimentProject --init-only
```

首次配置日历时可选择仅本地。第一条安装命令注册项目技能，第二条初始化项目。已有项目配置时跳过第二条。已部署同名技能时先核对版本，参阅[安装说明](experiment-workflow/references/setup.md)。在 Codex 中打开 **实验项目目录**，重新加载后选中 **`$exp`**。

### 从首次保存到次日续接

以下消息逐条发送。若已在桌面端创建演练记录，直接从第 3 步继续。

1. **开始**。发送 `$exp 开始一次模拟交接，先核对 A 和 B 的标签，再复核交接表。先展示准备清单，暂不保存。`
2. **保存**。发送 `已核对 A 和 B 的标签，均与清单一致。请预览记录。` 核对后发送 `确认保存，今天暂停，明天下午复核交接表。` 记下返回的实验编号并核对排期。
3. **续接**。将占位符替换为实际编号，发送 `$exp 继续实验 <实验编号>，列出已完成和待办步骤。` 执行后报告实际情况，核对预览再确认保存。
4. **收尾**。演练结果确实相符时，发送 `提交最终结果，A 和 B 的标签与交接表一致。` 检查结果、附件及库存核查回执。有缺项时补齐后复核归档状态。

**单步完成**只更新对应步骤。**整次实验完成**会触发结果核对与归档检查。缺少证据或库存尚未核实时，归档可能仍在等待处理。详见[归档规则](experiment-workflow/references/archive-module.md)。

## 版本与验证

- [桌面操作指南](experiment-workflow/references/desktop-guide.md) · [进度规划](experiment-workflow/references/progress-planning.md) · [1.3.0 验收记录](docs/labfolio-1.3-acceptance.md)
- [源码来源、构建和校验](docs/工作台规范影响矩阵.md) · [功能核对表](docs/工作台逐条核对表.md)

# 实验工作流使用教程

在 **Codex** 中使用 **`$exp`** 开始或继续实验。选定方法后，助手先展示准备清单，再按步骤收集实际操作、计算拟用量和预览记录。确认保存后，可凭实验编号补录、续接或提交最终结果。已有方法资料需要做成可复用模板时，在消息中输入 **`/expmodel`** 并附上来源文件。

## 两种工作模式与快速安装

已有实验项目，想直接通过 AI 对话生成桌面文件，可跳到[让 AI 在桌面生成实验工作台 HTML](#让-ai-在桌面生成实验工作台-html)。

### 模式一　Labfolio 桌面工作台

#### Windows 安装

适合在 **Windows x64** 上浏览记录、编辑文件和查看进度。**Labfolio 1.4.1** 已包含运行环境，日常离线查阅无需配置模型。以下两种安装方式任选一种。

1. **安装版**适合固定电脑。下载 [ExperimentDesk-setup.exe](https://github.com/kkkkkkunl/exp_helper/releases/download/v1.4.1/ExperimentDesk-setup.exe)，运行安装程序，选择安装位置，从桌面快捷方式启动。
2. **便携版**适合免安装使用。下载 [ExperimentDesk-portable.zip](https://github.com/kkkkkkunl/exp_helper/releases/download/v1.4.1/ExperimentDesk-portable.zip)，完整解压到独立文件夹，再运行 `ExperimentDesk.exe`。

#### macOS 下载与安装（预览版）

**Labfolio 1.4.1 的 Mac 版为预览版**，目标系统为 **macOS 13 及以上版本**。两版均内置 Python 运行环境，可单独安装。桌面版使用独立窗口，HTML 版使用默认浏览器。

> **预览版限制**　这四个安装包尚未完成 Mac 真机验收、Developer ID 签名和 Apple 公证，系统可能阻止启动。请保留系统安全设置，先用演练项目试用。

从屏幕左上角的苹果菜单打开「关于本机」，根据「芯片」或「处理器」选择对应行，再下载所需版本。

| Mac 芯片 | 桌面版（预览版） | HTML 版（预览版） |
| --- | --- | --- |
| **Apple Silicon**（M 系列） | [下载桌面版 · arm64](https://github.com/kkkkkkunl/exp_helper/releases/download/v1.4.1/Labfolio-1.4.1-macOS-arm64-desktop.zip) | [下载 HTML 版 · arm64](https://github.com/kkkkkkunl/exp_helper/releases/download/v1.4.1/Labfolio-1.4.1-macOS-arm64-html.zip) |
| **Intel** | [下载桌面版 · x86_64](https://github.com/kkkkkkunl/exp_helper/releases/download/v1.4.1/Labfolio-1.4.1-macOS-x86_64-desktop.zip) | [下载 HTML 版 · x86_64](https://github.com/kkkkkkunl/exp_helper/releases/download/v1.4.1/Labfolio-1.4.1-macOS-x86_64-html.zip) |

1. **安装应用**。双击 ZIP 解压，将 `Labfolio.app`（桌面版）或 `Labfolio HTML.app`（HTML 版）拖入「应用程序」，再双击启动。
2. **打开项目**。在「设置」中选择空文件夹创建演练项目，或打开含 `experiment-project.yaml` 的已有项目。两版共用同一台 Mac 上的项目列表和设置。
3. **使用桌面 HTML 文件**。允许访问桌面后，应用会生成 **实验工作台.html**。如需日后双击该文件直接编辑，请允许登录时启动本机连接。首次打开 HTML 时，核对浏览器和本机授权窗口的配对码，一致后再允许。
4. **连接不可用时**，HTML 文件仅显示只读摘要。可重新打开应用进入编辑模式。使用 **⌘S** 保存、**⌘K** 搜索。更多说明见压缩包内的 `使用说明.md`。

### 让 AI 在桌面生成实验工作台 HTML

在能执行本机命令的 **Codex** 中打开你的**实验项目文件夹**，确认里面有 `experiment-project.yaml`。如果还没有项目，先在 Labfolio 的「设置」中新建一个。按下面的情况任选一段发给 AI。

#### 已在 Windows 项目中启用 `$exp`

无需安装桌面软件。直接发送以下消息。

```text
$exp 请把当前实验项目接入工作台，在桌面生成“实验工作台.html”。
如果已有工作台，请刷新同一份文件。只更新工作台，不修改实验记录。
完成后请确认文件存在，并告诉我完整路径和已接入的项目数。
```

#### 已安装 Mac 预览版或 Windows 软件，未配置 `$exp`

先打开一次应用，再在 Codex 中发送以下消息。使用 **Mac 预览版**时请用这段话，确保 AI 调用应用内的 Mac 版工具。

```text
请使用本机已安装的 Labfolio，给当前实验项目生成桌面的“实验工作台.html”。
用应用自带的 Python 运行 workbench.py refresh --project "当前项目的实际绝对路径" --quiet。
Mac 请从“应用程序”里的 Labfolio.app 或 Labfolio HTML.app 的 Contents/Resources 目录
使用 python/bin/python3.12 和 app/scripts/workbench.py。
Windows 请从 ExperimentDesk.exe 所在目录使用 runtime/python.exe 和 app/scripts/workbench.py。
只刷新工作台，不修改实验记录。请核对返回的 html 路径和 projects 数量，确认文件确实存在。
```

#### 生成后如何使用

1. **找到文件**。默认在桌面双击 **实验工作台.html**。多个已接入项目共用一个入口。若曾自定义目录，以 AI 返回的实际路径为准。要改回桌面，在「设置 → 启动偏好 → 离线摘要目录」选择桌面路径，再刷新一次。
2. **连接编辑**。首次使用时可允许登录连接，随后在浏览器点击「授权此浏览器」，核对本机窗口的配对码后再允许。未连接时仍可查看只读摘要。
3. **后续刷新**。在同一对话里发送「请用刚才的方式刷新桌面的实验工作台，核对文件路径，不修改实验记录」。无需重新安装或另存网页。

### 建议的首次使用流程

1. 在**设置**中创建一个演练项目，或打开含 `experiment-project.yaml` 的已有项目。将项目和备份放在程序目录之外。
2. 用一份示例记录练习。先在阅读器中打开文件，标记重要内容，再编辑并保存。重新打开文件，核对改动。
3. 在进度视图中查看待办，完成一项后勾选并核对进度。需要跨天继续时，记录下一步和计划日期。
4. 如需在 **Codex** 中继续，按下方步骤为同一项目注册技能。已有配置可跳过初始化。

**安装版、便携版和 Skill** 共用桌面上的 **实验工作台.html**。首次允许当前用户登录连接并核对浏览器配对码后，双击文件即可进入内置阅读器，修改原件、勾选重要或完成，并与 AI 助手同屏工作。连接不可用时只显示摘要。详见[启动与恢复说明](../experiment-workflow/references/desktop-guide.md)。

### 模式二　Codex 对话式工作流

适合用 **`$exp`** 逐步记录、暂停和续接实验，或用 **`/expmodel`** 从资料生成模板。准备好 **Codex**、**Git** 和 **Python 3.9 及以上版本**。在 **PowerShell** 中执行以下命令，按需修改项目路径。已有源码时可直接进入仓库根目录。

```powershell
git clone --branch v1.4.1 --single-branch https://github.com/kkkkkkunl/exp_helper.git
Set-Location exp_helper
$experimentProject = 'D:/lab/my-experiment-project'
New-Item -ItemType Directory -Force -Path $experimentProject | Out-Null
py -3 -B experiment-workflow/scripts/install.py --project $experimentProject --host-only
py -3 -B experiment-workflow/scripts/install.py --project $experimentProject --init-only
```

在 Codex 中打开 **`$experimentProject` 指向的实验项目目录**，输入 `$exp` 核对入口。以上命令获取 **v1.4.1** 正式版源码。

## Codex 快速上手

在 Codex 中打开已初始化的实验项目，发送第一条消息时选中 **`$exp`**。以下用模拟样品演练，每个代码块单独发送。首次保存后，用助手返回的**实验编号**替换后续消息中的 `<实验编号>`。

### 1. 开始实验

```text
$exp 在当前项目开始一次样品交接演练。样品是模拟样品 A 和 B，先核对标签，再复核交接表。
```

### 2. 保存记录

```text
已核对模拟样品 A 和 B 的标签，交接表留到下次复核。请展示记录预览。
```

核对预览后发送确认。

```text
确认保存本次记录。
```

### 3. 暂停实验

```text
暂停实验 <实验编号>。标签核对已完成，本轮到此结束，下次复核交接表。
```

### 4. 继续实验

如果另开对话，先选中 **`$exp`** 再发送。

```text
继续实验 <实验编号>，本次只复核交接表。
```

### 5. 提交最终结果

```text
这是实验 <实验编号> 的最终结果。交接表已复核，模拟样品 A 和 B 的标签与登记一致。请整理进本次记录。
```

## 1. 首次安装

### 注册入口并初始化项目

需要 **Python 3.9 或以上版本**。在包含 `exp/`、`experiment-workflow/` 和 `expmodel/` 的源码根目录运行下列 PowerShell 命令，把示例路径替换为实际的**实验项目根目录**。命令以 Python 3.9 为例，使用更新版本时替换对应的版本号。已完成的步骤可以直接跳过。

```powershell
$experimentProject = 'D:/lab/my-experiment-project'

py -3.9 -B experiment-workflow/scripts/install.py --project $experimentProject --host-only
py -3.9 -B experiment-workflow/scripts/install.py --project $experimentProject --init-only
```

| 步骤 | 创建或补齐的内容 | 如何确认 |
| --- | --- | --- |
| 注册 Codex 入口 `--host-only` | 在项目的 **`.agents/skills/`** 部署 `exp`、`experiment-workflow` 和 `expmodel` | 在 Codex 打开目标项目，输入 `$exp` 并选择实验工作流入口 |
| 初始化实验项目 `--init-only` | 补齐 **`experiment-project.yaml`**、**`samples/`** 和 **`skills/analysis/index.json`** | 检查命令返回 `ok: true`，核对目标项目和配置文件 |
| 安装配套技能 `skill_store.py install` | 将所选实验或分析技能登记到项目技能库 | 按技能名称核对索引。仅在所用方法或分析任务需要时执行 |

如果 `$exp` 没有出现在候选列表中，先核对当前打开的项目是否为安装目标，再重新打开项目或重启 Codex。如果安装器报告同名技能已存在，先检查该项目已有的技能。配置文件存在时，`--init-only` 保留已有配置。只有选择个人全局部署时，才使用 `--user --host-only`。完整部署方式见 [安装说明](../experiment-workflow/references/setup.md)。

### 选择方法和日历

- **方法来源**可以是项目已登记的方法模板，也可以是你在对话中明确给出的方案。首次初始化的方法模板列表为空。需要把现有资料发布成模板时，参照第 4 节。
- **配套技能**按方法和任务安装。以仓库附带的**细胞 RT-qPCR** 为例，`cell-qpcr` 处理执行阶段的计算，`qpcr-ddcq` 处理明确请求的结果分析，两者分别安装。下列命令在源码根目录运行。要使用内置 qPCR 方法，还要按 [细胞 qPCR 接入说明](../sub_skill/cell-qpcr/references/integration.md) 登记 **2.0.0** 方法模板和所需的分析映射。

  ```powershell
  py -3.9 -B experiment-workflow/scripts/skill_store.py --project $experimentProject install --source sub_skill/cell-qpcr
  py -3.9 -B experiment-workflow/scripts/skill_store.py --project $experimentProject install --source sub_skill/qpcr-ddcq
  ```

- **日历**可以稍后接入。需要排期时，在当前项目指定日历服务和目标日历，按提示完成连接授权。未接入时可正常保存实验，已生成的阶段待办会保留为待同步。见 [日历接入说明](../experiment-workflow/references/calendar-integration.md)。

## 2. 完成一次实验记录

可逐条发送的对话指令见 [快速上手](#快速上手)。

### 开始实验并核对准备清单

在目标项目的新对话中选中 `$exp`，说明你要开始的实验、选定的方法或方案，以及已有样品。同一对话已进入工作流后，可以直接发送后续消息。

首次开始时，助手先按已选方案列出**实验前准备清单**，涵盖本次计划中的试剂、耗材和样品，再给出第一步提示。选定方法后自动取默认记录表，无默认时取通用表。可为本次实验换表，首次正式保存固定两类版本。见 [实验前准备清单](../experiment-workflow/references/preparation-checklist.md) 和 [阶段记录说明](../experiment-workflow/references/stage-record-module.md)。

### 报告实际操作，确认后保存

可以用自然语言一次报告多个步骤。明确写出哪些步骤已完成、涉及哪些样品，以及实际日期、时间或用量。助手集中核对影响当前记录的缺项和冲突。实测值以你提供的数据为准，模板预设会先展示供确认。

- **时间**默认按北京时间理解，正文以 **`HH:mm`** 记录。“刚刚”等相对表达会先换算成候选时间，待你确认。
- **计算**在当前步骤的输入齐全时展示输入、单位、依据和拟用量。实际操作及归属明确后，计算随当天对应操作留痕。实际用量按你报告的操作单独核查。
- **保存**前核对预览里的操作、样品和数量，核对后明确确认保存。普通数值或步骤回复先留在会话中，首次保存时才分配**实验编号**。

保存后，助手核查本轮**库存**。从记录推导出的库存变更先展示具体清单，你可单独确认。拟用量仅用于计划，实际出入库以真实操作为据。见 [普通记录与补录](../experiment-workflow/references/record-module.md)、[实验技能与计算](../experiment-workflow/references/experiment-skill-module.md) 和 [库存模块](../experiment-workflow/references/inventory-module.md)。

### 暂停、排期与续接

**暂停**会保存已执行的部分。使用**阶段模板**时，工作流还会根据模板将剩余步骤列为待办。需要排期时，可以随暂停消息提供日期、开始时间和预计时长。已连接日历时，以实际同步回执为准。

续接已保存实验时，提供原编号和本次拟执行的步骤。按北京时间**跨天续接**时，准备清单只覆盖这些步骤。同日已展示过清单时，直接进入操作提示。如果使用旧实验样品开展**新实验**，提供来源实验编号和样品信息。工作流会在首次保存时分配新编号并保留样品来源。见 [阶段记录说明](../experiment-workflow/references/stage-record-module.md) 和 [日历接入说明](../experiment-workflow/references/calendar-integration.md)。

### 标记实验完成与提交最终结果

实验列表可筛选**全部、进行中、已完成**，默认全部，进行中优先，组内按最近更新时间倒序。勾选完成只更新状态和时间，缺项不阻止完成，取消后恢复进行中。明确提交**最终结果**时才整理相应文字、数字、图表或附件，整理不改执行状态。

需要**数据分析或绘图**时，另行说明数据来源和所需输出。初步数据可先在对话中讨论，附件随明确的保存或结果整理请求处理。正式保存时后台核验原件、关联附件、保留历史并备份。见 [结果整理与分析](../experiment-workflow/references/result-module.md) 和 [后台保护规则](../experiment-workflow/references/archive-module.md)。

## 3. 补录、查阅和更正

| 场景 | 所需信息 | 工作流处理 |
| --- | --- | --- |
| 查阅已有记录 | 实验编号和要查看的内容，如进度、待办或记录路径。 | 按编号读取已保存状态。 |
| 补录已发生的操作 | 实验编号、实际操作及其发生时间。 | 预览补录内容，确认后更新。 |
| 更正已保存内容 | 实验编号、需要更正的字段、新值和更正依据。 | 保留原值和更正依据，必要时提示复核受影响的结果或后续步骤。 |
| 核对实际库存 | 实验编号和需要核对的轮次。 | 展示实际库存清单及待处理项。 |

默认配置下，正式记录位于项目的 **`实验/<实验编号>/实验记录.md`**。项目另设知识库路径时，从该路径查找实验目录。已保存记录的正文或受管属性发生变更前，完整旧版进入项目根的 **`history/`**。见 [记录规则](../experiment-workflow/references/record-rules.md) 和 [归档规则](../experiment-workflow/references/archive-module.md)。

## 4. 从资料发布可复用模板

1. 上传要采用的 **SOP**、已有记录或相关附件，在同一条消息中输入 `/expmodel`，写明目标项目、方法名称及来源范围。只采用部分内容时，注明具体章节或附表。
2. 核对候选方法的**来源定位**、步骤、待填字段和空白记录。如果来源存在冲突或缺项，按预览确认采用哪一项，并补齐阻断发布的信息。项目已有同名方法时，先看版本差异。
3. `$expmodel` 生成的**方法模板**和**记录模板**可以分别人工修改，校验通过后成对发布。只改一份时复用另一份的版本。可在模板中心或 `$expmodel` 修改已有默认配对，无须重新发布。工作台与 `$exp` 为新实验取最新默认表，临时换表只影响本次实验。

见 [模板生成与发布规则](../experiment-workflow/references/template-generation.md)。

## 开发与验证

测试脚本、测试辅助文件、测试固定数据和测试生成物统一放在项目根 **`test/`** 下。生产工具放在各技能的 `scripts/` 中。已配置本地测试目录的开发者可在源码根目录运行 `py -3.9 -B test/run.py`。

# stage-templates Specification

## Purpose

为不同类型实验提供可复用的阶段模板和交互执行规范，使用户能按已有方案从适当入口开始、暂停后继续及分样品推进，以独立版本和默认关联选择本次记录表，同时区分本次记录收尾、实际步骤执行和模板整体完成状态。

## Requirements

### Requirement: Stage template authoring contract
阶段模板 SHALL 声明稳定的阶段与步骤标识、顺序或允许分支、入口、暂停点、继续条件、输入与产物及字段规范。字段 SHALL 说明含义、数据类型、单位要求、必填性和允许的未知类别；系统 SHALL 拒绝不完整或引用无效的阶段结构，并允许旧普通模板继续使用。

#### Scenario: Template refers to a missing next stage
- **WHEN** 新模板的后继或入口指向不存在的阶段
- **THEN** 系统报告具体结构错误，不按该错误路径提示操作

### Requirement: Templates provide structure while skills provide calculations
方法模板 SHALL 提供实验流程、输入及记录字段和可选的实验级技能绑定。实验级技能 SHALL 执行并校验计算。待配制溶液的公式 SHALL 由所选方法模板定义，其余实验计算公式 SHALL 由对应技能定义。系统 SHALL 支持按所选方法模板的明确绑定配置定位技能。正式记录的章节 SHALL 依照记录模板，已执行事实 SHALL 来自实际操作信息。既有 qPCR 方法、专业计算及历史快照 SHALL 沿用原版本依据。缺少所需专业技能时，系统 SHALL 暂停依赖该技能的计算。

实验方法模板 MAY 单列「上样计算」栏目供填写或查阅。生成新正式记录时，系统 SHALL 将有明确归属的上样计算置于当天对应实际操作之后，作为该操作内的条目。

创建或更新普通及阶段方法模板时，系统 SHALL 将方法中出现的试剂区分为待配制溶液和即用型。待配制溶液 SHALL 定义公式及其所需输入、单位、输出和来源。即用型 SHALL 记录使用所需的用量信息。缺少待配制溶液的公式时，系统 SHALL 支持用户明确要求保存草稿，并 SHALL 在补齐前阻止发布该版本。

#### Scenario: Start with a template-bound experiment skill
- **WHEN** 用户确定的模板明确绑定一个实验级技能，且没有优先的明确技能选择
- **THEN** 系统加载该技能按当前步骤计算和校验，待配制溶液采用所选方法版本的配制公式

#### Scenario: Keep the deferred qPCR template unchanged
- **WHEN** 实施本次通用工作流更新
- **THEN** 既有 qPCR 模板与历史快照按原版本选用，缺少所需专业技能时只暂停相关计算

#### Scenario: Use a method template with a separate loading calculation section
- **WHEN** 所选实验方法模板单列「上样计算」，且对应实际操作及计算归属已经确认
- **THEN** 模板保留该栏目，新正式记录在当天对应实际操作内容之后呈现计算条目

#### Scenario: Save an incomplete reagent draft
- **WHEN** 待发布方法中有溶液需要配制且缺少公式，用户明确要求保存草稿
- **THEN** 系统保存待补草稿并标识缺项，已发布的方法版本仍可用，草稿在补齐之前不能发布或选作实验方法

#### Scenario: Publish a method containing a ready-to-use reagent
- **WHEN** 方法涉及即用型成品，待配制溶液的公式及其他发布条件均已校验
- **THEN** 系统可发布方法，即用型条目保留必要用量信息

### Requirement: Confirm template parameters and preserve actual measurements
模板预设值 SHALL 先作为参考展示，实际操作参数须由用户提供或明确确认所列值；用户 SHALL 能集中确认本阶段所列参数。实测结果 SHALL 有用户提供的实际来源。该规则 SHALL 同样适用于旧普通模板。

#### Scenario: Confirm listed operating parameters
- **WHEN** 用户明确确认本阶段按已展示参数执行
- **THEN** 对应参数得到确认，但没有提供的测量结果仍保持未知

### Requirement: Freeze and explicitly migrate template content
实验开始保存时 SHALL 固定模板版本及内容，跨会话继续不自动采用更新模板。升级 SHALL 展示阶段及字段映射和影响，经明确确认后执行，并保留原版本来源。

工作台和 `$exp` 首次正式保存 SHALL 固定实际使用的两类版本、内容、本次章内栏目与映射，保留通用表来源与版本。`$expmodel` 生成的模板可人工修改，成对发布时两类独立记版，复用未改版本。

方法版本的配制公式 SHALL 随该版本发布。调用该方法时，系统 SHALL 用所选版本的公式和本次输入计算，并展示单位、依据和结果。首次正式保存 SHALL 固定实际使用的方法版本及公式依据。显式升级 SHALL 展示公式差异和受影响的计算，保留原版本依据。

#### Scenario: Resolve similarly named blank forms by the saved association
- **WHEN** 项目中同时有“细胞计数记录表”和“细胞计数记录表（复测）”，方法 v2 保存时关联后者，用户选定该方法 v2
- **THEN** 系统直接使用“细胞计数记录表（复测）”，即使前者更新时间更晚也使用已登记的表。

#### Scenario: Edit one experiment and resume it after a template update
- **WHEN** 两次实验均选用方法 v2 及默认记录表 v2，用户在实验 A 中增加一行并填写数据，首次正式保存 A 后发布带新列的记录表 v3 并将其设为方法 v3 的默认表
- **THEN** 仅 A 包含本次新增行和数据。再次打开 A 时仍使用 v2 的列和自身数据，实验 B 与项目空白表均不含 A 的填写内容。新建实验选用方法 v3 时使用 v3 的表头。

#### Scenario: Template file changes after pause
- **WHEN** 原模板文件更新后继续已有实验
- **THEN** 实验继续使用已固定内容，不因文件路径相同而切换版本

#### Scenario: Resume an experiment after a recipe revision
- **WHEN** 实验以方法 v2 正式保存，随后发布了修改配制公式的 v3，用户恢复该实验
- **THEN** 恢复后的实验按 v2 的公式计算。用户明确要求升级时，系统先展示公式差异及受影响的计算，经确认后采用 v3 并保留 v2 的依据

### Requirement: Per-sample progress and inherited entry
系统 SHALL 按具体样品维护阶段与步骤进度，允许集中填写同一步骤。新实验从中间入口使用既有样品时 SHALL 关联来源，前序内容标明承接而非本次已执行，并核对模板继续条件。

#### Scenario: Only one sample proceeds
- **WHEN** A 和 B 完成同一步骤后仅 A 继续
- **THEN** B 的实际进度保持原样，系统不将其后续步骤标为已执行

### Requirement: Pause closes only the executed portion
明确暂停 SHALL 保存已执行部分并视为本次阶段完成；未执行步骤 SHALL 保持未执行并进入日历待办，缺数据另列待补。意外中断或会话停止 SHALL 不自动证明已满足模板继续条件。

#### Scenario: Pause after two of three steps
- **WHEN** 三步阶段仅前两步已做并输入暂停
- **THEN** 已做部分完成收尾，第三步仍未执行并保留待办，阶段收尾不自动完成对应剩余日历事项

### Requirement: Explicit branches and real retry attempts
用户 SHALL 能选择模板允许的分支；超出模板的调整须先展示确认，实际偏离如实记录。同一实验真实阶段重做 SHALL 新增尝试并保留原尝试及消耗，仅改变涉及样品；完整重复实验使用新编号。

#### Scenario: Retry one failed sample
- **WHEN** 仅 A 样品阶段失败后真实重做
- **THEN** 系统为 A 保留新的尝试和实际消耗，B 的进度不变，原失败尝试保留

### Requirement: Resolve the paired blank record by method version

每个方法版本可指定一份默认表，多种方法可共用同一表。旧配对作为默认关联。技能成对发布只设置确认的关联，单独发布自定义模板不改配。用户可单独修改默认配对，无须改动内容或重新发布。

用户在工作台或 `$exp` 新建普通或阶段实验并选定方法版本后，系统 SHALL 按版本标识自动取最近生效的默认记录模板，未指定默认表时采用通用记录模板。用户可为本次实验更换表，不改项目关联。系统 SHALL 在会话中创建独立填写稿，首次正式保存前沿用会话草稿规则。增删行、填写或更正仅影响本实验。正式记录须保留必需章节、名称、层级和顺序，章内内容可空。字段差异可补充空栏目、手动映射或忽略，不得据此填写实测值。首次保存后续接使用已固定的快照。

#### Scenario: Repeat the same method

- **WHEN** 两次新实验选择同一方法版本
- **THEN** 自动生成两份独立记录，起始章节和表头一致；在实验 A 填值或增行后，实验 B 和项目中的空白模板均保持原样。

#### Scenario: Resume a saved experiment after publication

- **WHEN** 实验 A 在同一会话内按第一版填写并首次正式保存，随后发布增加新列的第二版并明确设为默认，再用同一方法新建实验 B
- **THEN** A 首次保存及重新打开时保留第一版表头和自身数据，B 自动使用第二版空白表，两次均无需另选空白表。

#### Scenario: Resume after new pair is published

- **WHEN** 新版本已经发布，用户继续此前按旧版保存的实验
- **THEN** 仍使用旧方法和对应旧样式，显式升级按既有版本迁移规则处理。

#### Scenario: Open a legacy method

- **WHEN** 所选旧方法没有配套空白记录声明
- **THEN** 使用原通用记录模板，保留原方法的选用及记录行为。

#### Scenario: 本次更换记录表
- **WHEN** 默认表是甲，用户为本次实验选用乙并忽略一个未匹配字段
- **THEN** 首次保存固定乙与本次字段选择，必需章节完整。下一次新实验仍自动使用甲，原方法和两份共享表不变

#### Scenario: 默认版本不可读取
- **WHEN** 已登记的默认版本缺失或损坏
- **THEN** 指出失效关联，允许恢复原版本或明确选用其他表，包括通用表。不得按同名或最新版本静默替换，也不覆盖已保存的快照

#### Scenario: 人工改配后继续原实验
- **WHEN** 方法版本不变，用户将默认表从甲改为乙，随后继续先前选用甲的实验并新建另一实验
- **THEN** 原实验保留甲的快照，新实验自动取乙。为新实验临时换回甲不改变项目中乙的默认地位

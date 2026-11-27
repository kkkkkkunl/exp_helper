# 实验前准备清单

## 触发时点

1. **开始新实验**。用户明确要开始且方法或方案已选定后读取模板，按其选定的入口和分支生成清单。先展示整次实验的计划物料，再提示第一步操作。
2. **继续同一实验**。确认当前意图是继续实际执行。已保存实验先按阶段模块 `resume` 或按普通记录识别原编号。同一会话续接未保存实验时沿用该会话中的方案、进度和已展示日期。按北京时间判断是否需要提醒。
3. **处理本次执行范围**。续接只传这次拟做的步骤。用户明确安排重做时给对应步骤加 `retry: true`。本次范围只有一部分已知时保留已知部分并提示待确认。只补录、只查状态或模板、比较备选方案时直接走原入口。

## 生成与展示

用脚本的标准输入传入 JSON。已有方法的首次清单应传会话已经选定的模板名、版本和完整模板对象。已保存实验用编号读取冻结的快照。此前已确认的物料调整可从该实验的已保存方案或原始输入核对，确认仍适用后带入本次提醒。

```text
py -3.9 -B scripts/preparation_reminder.py --project <项目根> prepare --file -
py -3.9 -B scripts/preparation_reminder.py --project <项目根> receipt --file -
```

| `prepare` 输入 | 用途 |
| --- | --- |
| `intent` | 实际启动用 `start`，明确继续用 `continue` |
| `template`、`template_version`、`session_template` | 已选的新实验方法及完整快照候选，沿用阶段模块的会话对象 |
| `experiment` | 已保存实验的编号 |
| `plan` | 已确认的方案原文。与模板并用时，用于补充或明确修改本次条目 |
| `entry`、`branches` | 已选阶段入口，及从阶段 ID 到已选后继阶段 ID 的映射 |
| `steps`、`scope_confirmed` | 续接的拟执行范围。每项含 `stage`、`step`，可选 `sample`、`retry`。普通方法的 `stage` 用明确的步骤或分组名，只有分组时可省略 `step`。范围明确后才将 `scope_confirmed` 设为 true |
| `samples` | 已确定的本次样品。每项含 `id` 或 `name`，已能归属时同时提供 `stage`、`step` |
| `template_mentions`、`plan_mentions` | 对已有正文的可核对条目。每项含 `category`（reagent、consumable、sample）、`name`、已有原文的 `quote`、已能确认的 `stage`、`step`。同一摘录出现多次时提供原文的 `line`。来源明确无需求时可用 `status: none` |
| `session_progress` | 未保存实验的会话内进度。沿用 `stage_progress` 结构，只有用户明确报告已执行的步骤使用 `executed: true` |
| `session_deliveries` | 同一未保存实验在会话中已成功提交的提醒凭据。每项为 `date`、`dispatch_id` |

自动读取方法的结构化试剂目录及明确标以试剂、耗材、样品的正文。旧模板将物料写在表格或自然语言中时，从原文提取后传相应的 mentions。条目的类别、物料名称和适用范围须能从原文核对。已确认的替换可在 `plan_mentions` 中用 `replaces` 指向相同范围的原条目编号或原名称。先核对存在冲突的来源，未知范围保留为待确认。清单中的内容表示计划需求，实际使用及库存核查仍走各自流程。

### 确认会话交付

1. 返回 `dispatch` 时，先发送 `result.message` 到当前会话中用户可见的消息，再发操作提示。宿主支持同一轮内发用户可见的进展消息时，用该消息提交清单。只把 CLI 输出保留在工具结果中属于生成阶段。
2. 用户可见消息提交后，立即用 `receipt` 传原 `date`、`dispatch_id`、已有的 `experiment`，以及 `outcome: submitted`。明确提交失败时用 `failed`。未获实际提交依据时保留未交付状态。
3. 返回 `shown` 时直接继续操作。返回 `awaiting_delivery` 时沿用在途发送，待收到结果或到期后再检查。返回 `needs_plan` 时先确定方案。原发送标识用来确认原消息，重试获得新的发送标识。
4. 未保存实验的 `shown` 凭据仅留在当前会话。首次获授权保存时，普通与阶段实验均可使用阶段模块的 `preview/save`，两次输入携带相同的 `preparation_deliveries`，即该实验的已交付凭据列表。已保存实验的续接确认直接由 `receipt` 处理。

## 使用示例

- **普通方案**。用户说“按已选的演示方案开始这次记录与检查”。方案明确分为交接和复核，首次清单先展示两个分组。
- **阶段续接**。用户次日说“继续原编号实验，今天只做第二阶段的核对”。先展示该步骤所需物料，再提示操作。同一天再次通过同一编号继续时直接提示操作。

# 进度报告与本地规划

## 自动管理优先

宿主及工作台 AI 先按[对话规则](conversation-automation.md)判断任务。自动管理开启且用户明确的操作走共享工具。下文的确认流程用于关闭自动管理、用户指定预览和待采纳建议。对已成功自动提交的内容不重复确认。

## 识别和只读检查

**宿主负责提取语义**。用户报告进度时，即使没有说“保存”，也要检查全部剩余工作。普通会话只保留内存预览。明确暂停、最终结果、桌面单步勾选继续走原入口。按[阶段记录](stage-record-module.md)核对实际操作及样品，不从日程、推断、历史或当前日期推导执行证据。

1. 在主技能目录运行 `py -3.9 -B scripts/progress_planning.py --project "<项目根>" context`。后续命令替换末尾的子命令。输入使用标准输入 UTF-8 JSON，读取输出的 `ok` 和 `result`，不落盘保存请求和预览。
2. 传入 `eid` 或未绑定的 `plan`。有多个候选时传 `candidates` 数组，每项只含一种标识。`identify` 时仅核对归属，保留原话。沿用返回的步骤、方案版本和手工调整。继续实验时同时查原阶段快照、已保存记录与对话。遇到 `pending` 先查对应回执。
3. 使用 `preview` 输入同一身份、稳定唯一的 `action_id`、下表中的 `kind` 和本轮信息。新动作使用新标识。仅在用户明确给出最早时间时填 `start`，否则按项目时区从当前半天开始。时间对象含 `date` 和 `period`（上午或下午），精确时段须有 `time` 和 `end`。

| 用户表达 | kind | 核对范围 |
| --- | --- | --- |
| 今天整理完了原始图片 | complete | 只把已完成步骤列入 `completed` |
| 今天整理原始图片 | plan | 保留计划语义 |
| 只整理了一半 | partial | 记录原进度，保留整步未完成 |
| 连续补充数值 | value | 只记本轮实际值 |
| 补录 | backfill | 仅明确执行时传 `executed=true`，只填实际日期 |
| 明确变更安排 | change | 调整所选计划 |
| 明确延期 | delay | 用 `delay` 将受影响起点的步骤 ID 映射到最早可用时段 |
| 复访 | resume | 核实条件，逾期本身不触发改期 |

### 输入示例

下例假定当前方案已有整理和统计两步。标识均取自当前上下文。执行事实用 `raw_input` 留存原话、`fact` 表示可写入的事实，可附 `actual_date`。也可按阶段入口给出真实的 `operations`、`actual_values`、`method_operations`、冲突及库存清单。`completed` 的键为原步骤 ID，值为本次完成的样品 ID 数组，无样品的步骤使用空数组。

```json
{
  "eid": "20261212-100000",
  "action_id": "report-001",
  "kind": "complete",
  "raw_input": "今天整理完了原始图片",
  "fact": "已整理原始图片",
  "completed": {"sort": []},
  "suggestions": [
    {"work": "verify-ids", "title": "核对编号", "independent": false,
     "with": "statistics", "source": "context", "reason": "对话已约定在统计时核对"}
  ]
}
```

## 预览与选择

### 建议与依据

- 依据[共享预览规则](conversation-preview.md)推定余项。仅有参考模板即可提出候选。context 默认读取已保存的实验快照或计划版本。需要另查项目模板时传 `reference_template` 名称，明确参考项目默认或唯一模板时可传 true。返回的 `reference` 只作资料，不能填入选用方法、快照或实际操作。用到该资料时将同一查询参数和 `reference_hash`（reference.sha256）带入 preview。若返回 `reference_error`，仅暂停依赖该资料的推断。对话内已提供的模板可直接用作推断依据。尚无实验或计划时只在会话中列候选，不分配编号或写日程。

- **检查全部余项**。从当前方案、已确认的前后关系和手动步骤开始。缺少后续工作时，宿主结合现有内容主动提供有依据的可选建议。用稳定的 `work` 表示同一工作，改写标题时沿用原标识。已有步骤用其 ID 或已存 work。不得将原话或本轮未保存的事实复制到计划字段。仅提供可独立保存的计划标题、依据引用及理由。
- `suggestions` 按当前指令 `instruction`、本实验方案或对话 `context`、同项目同方法历史 `history`、通用推断 `inference` 取舍。历史项提供与当前一致的 `project` 和 `method`。无快照时仅按已明确的方法填写 method。注明可核对的 `reason`，推断标明 **AI 推断** 和理由。新直接证据用稳定的 `evidence` 引用，说明变化。不能以改标题或更换会话作为新证据。
- 只有需要独立排期的事项用 `independent=true`。其余用 `with` 指向原步骤。`choices` 按 work 指定 accept、reject、skip 或 long。默认接受仅用于预览。取消勾选对应 reject，确认后在本实验抑制。仅本次跳过用 skip。明确长期偏好才用 long，限本项目同方法。用 `preferences` 查阅，明确撤销后向 `revoke` 传入含 `key` 的对象。用 `history` 查方案变更。
- `edits` 每项给出 id、op、reason。约束可指定 depends（步骤 ID 列表）、allow_groups、deadline、branch_pending、fixed、group。删除或合并限尚未执行且无已关联安排的计划步骤，合并指定 into。对已排期步骤，先在工作台核对其日程归属。日程共用 group 不改变步骤总数。

### 排期与展示

- `rows` 包含全部余项与原时间、候选时间。先展示 `next`、事实与意图、选中变化、来源、条件、覆盖范围及 `before` 到 `after` 的分数、百分比和变动原因。`full` 为真才主动列全表，其他输入只展示变化与下一步。要求展开时传 `expand=true`。展示拟提交的记录增量和库存清单，明确哪些仍需核实。
- 按 `ref` 选择日程。分组时引用“步骤 ID/样品 ID”。`verify` 标明前置条件，复访时提示核实。允许周末，部分占用也避开该半天。其他项目仅显示占用。未定分支、循环或缺少前置时核对相关项。以 `times` 指定时间，`omit` 列出不选的安排。仅显式锁定日期受保护。手工或来源不明的未锁定安排按预览授权范围调整，不额外逐项授权。写入前复核日期与锁定，变化后重新预览。旧接口的 `move` 参数不能代替用户授权。逾期候选须列入 `late`，指定时间冲突的替代候选须列入 `alternate`。这些选择变更都先重新预览。直接拖动仍按工作台间隔联动并跳过锁定日期。
- `matches` 中只展示本项目可核对的归属、范围、时间。仅暂缓有关候选。由用户通过 `links` 按 ref 选择已有日程 ID 或 new，不能按相似标题自动覆盖。

## 确认和恢复

1. 当前预览回复“确认”即授权本次阶段事实与选中排期。明确限定优先。向 `confirm` 传入含原 `request`、完整 `preview` 结果和 `decision` 的对象。只存记录不记拒绝偏好。只排期不保存原话、执行事实或库存，相关前置条件待核实。库存仅在用户已确认该清单时附 `inventory_hash`。修改后再预览使用更新请求。取消整份预览直接丢弃。
2. `reconfirm` 仅展示 differences，保留选择，使用返回的新 preview 重新取得确认。正文有人工变化时，先合并核对，用户认可合并内容后附实际记录哈希 `merge_hash`。不得跳过冲突确认。
3. 按 record、steps、todo、calendar、progress 和 inventory_status 分别报告结果。日历 pending 表示待恢复。仅对已授权动作向 `recover` 传入 action_id。先查证旧事项，恢复时有变化则用新动作标识、change 或 delay 和 `replaces` 原标识重新预览未完成排期，再确认只排期。已成功的阶段记录和库存不能重放。结果未知时先核对原件和回执。
4. 缺少主脚本、配套日历模块或规划版本不兼容时，保留会话候选，报告本地能力缺失和未提交项。回退只读原记录，保留规划回执，恢复配套版本后再处理未完成事项。仅按[日历接入](calendar-integration.md)中的真实外部回执报告同步。

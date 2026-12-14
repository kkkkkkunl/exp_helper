# 阶段式交互记录

仅在用户选用方法、更换记录表、使用阶段模板、暂停、继续、继承样品或提交最终结果时读取。结构定义按需读 [模板规范](stage-template-rules.md)，有日历动作时才读 [日历接入](calendar-integration.md)。

## 会话行为

普通进度报告先按[主动规划](progress-planning.md)预览，确认时由规划入口调用阶段保存一次。只排期不调用记录保存。显式暂停与最终结果继续按下列规则办理。

1. 识别已有实验或新实验。已有实验先 resume；新实验预览阶段不分配编号。使用旧样品开展新实验另建编号，前序操作只链接来源。
   新实验选定普通或阶段方法后，立即用 `stage_templates.py --project <项目根> --name <方法名>` 读取方法和最新生效的默认记录表。可为本次实验更换表，不更改项目默认配对，在会话中独立复制填写稿，并记住所选 `template`、`template_version` 和完整返回对象 `session_template`。首次保存的预览与保存均传入这三个字段，并核对实际使用的两类版本与栏目结构均已固定。旧方法没有配套声明时使用通用模板；已声明但损坏时报告方法、版本及路径，由用户恢复或另选，不静默回退。仅本次换表使用 `--record-name` 和 `--record-version`，显式选通用表用 `--generic-record`。章内字段可补充、映射或忽略，保留必需章节名称、层级及顺序。每次实验各自持有填写内容，不能修改项目空白模板。保存后续接使用实验快照，显式升级遵循既有映射规则。
2. 按模板步骤集中提示相关字段。用户自由文本或多步骤输入由会话整理为结构化 values，只追问缺项和冲突；返回的 prompts 提供模板字段与条件依据，不补造流程。模板预设须先展示确认，实测结果必须有实际来源。
   实验及方案确定后同时遵循 [实验技能模块](experiment-skill-module.md)，按当前步骤从 skill 取得计算规则。模板不执行计算，预览返回 calculations 与技能状态；缺参仅暂停相关计算。
   预览还返回 `questions.questions` 与编号 `questions.fallback`。宿主优先以问答框一次提出当前步骤最多三个独立的阻断问题；有可靠候选时供选择，其余开放输入。后续依赖问题下一轮再问，已提供值不重问。无问答框时用 fallback 原样集中追问；冲突未解决或相对时间未确认不得保存为事实。
3. 普通参数回答保留在会话内。不要为了预览在项目中保存草稿 JSON、原话文件、调用 start、分配编号或生成库存计划。可用 Python API 内存对象，或 CLI `--file -` 从标准输入传入 JSON；执行加 `-B` 避免生成字节码文件。
4. 预览展示完整拟写记录、待补项、真实步骤和具体库存清单。用户确认后才 save，携带该次 preview_hash 和确认来源；若清单已明确获确认，另外携带所展示 inventory.hash。没有清单确认也可保存独立记录，库存保持等待。
5. 用户说“暂停”：保存已做部分并完成本次阶段收尾，剩余步骤仍未执行，转入日历待办。没有规程依据时不把记录暂停解释为可以直接继续实际操作。
6. 每个后续阶段维护一个日历事项。先保存，再按精度补问缺项。日期与上午或下午足以本地排期。精确排期需要日期、开始时间与结束时间或时长。外部转换须经用户同意，远端同步以真实回执为准。

## 动作输入

`stage_workflow.py` 的 preview/save 接受相同 JSON。输入文件只能在已获对应保存授权后写入项目；纯预览使用标准输入或会话内对象。

| 字段 | 内容 |
|---|---|
| action_id | 稳定动作标识；重放沿用，真实新操作使用新值 |
| action | confirm、pause、final_results、correct、upgrade |
| raw_input | 该次用户原话，保存时作为来源；不得用模型编造的输入替代 |
| experiment | 已有编号；新实验省略 |
| template / template_version / entry | 明确选择的方法模板、会话选定版本和合法入口；新实验首次保存须携带选定版本 |
| session_template | 新实验在会话选定时读取的完整模板对象；首次保存前保留在内存并传入预览和保存 |
| preparation_deliveries | 可选。首次保存的预览和保存可携带本实验会话内已展示提醒的日期及发送标识。按[实验前准备清单](preparation-checklist.md)从实际交付结果取得 |
| experiment_type / experiment_skill / plan | 已确定实验类型、可选明确技能选择或用户方案；不靠关键词猜测开始意图 |
| calculations | 独立计算数组，包含 id、calculation、sample、stage、step、inputs、params、可选 depends_on 与更正 reason，详见实验技能模块 |
| skill_evidence_hash / skill_upgrade | 可选的既有计算依据绑定／明确技能升级（skill、confirmed、reason）；升级须展示前后依据、文件差异及影响后确认 |
| actual_date / purpose | 用户提供或可追溯的实际日期及目的 |
| samples | 已有具体样品编号列表 |
| operations | sample、stage、step、executed 和 values；只对实际执行设 true。用 actual_date 指定操作日期，未单列时可用本次明确提供的实际日期。可提供稳定 operation_id 区分重复操作 |
| method_operations | 普通记录中可关联计算的实际操作数组。每项提供 sample、stage、step、text 以及 actual_date，可选 operation_id 和 attempt。其他说明沿用 method_text |
| calculation_links | 计算标识到操作标识的映射，用于明确重复或补录操作的计算归属 |
| values | 字段 id → value、unit、source；实际输入为 user。直接报告的实际时刻用字符串值并标明 kind: time |
| confirmed_fields | 当前步骤中用户已明确确认的模板操作参数 id；不能确认缺失实测值 |
| inventory_items | 本轮实际库存事件，保持稳定 event_id；未登记试剂不自动建账 |
| inventory_review | 无变化时 mode: none 和实际核查 reason；不能因没列事件就假定无变化 |
| results / result_scope | 本次结果 id、text、files、missing 及明确范围 |
| submission_kind | 对话中显式调用 final_results 时必须为 final。正式记录上的手动完成由工作流直接处理 |
| important | 可选布尔值；缺失默认普通，已有选择保留 |
| conflicts | 当前输入存在的字段冲突；列明 field、候选 values，解决后标记 resolved，未解决不得保存 |
| actual_values | 单项实际值列表：label、value、raw、source=user、可选 unit；直接报告的实际时刻标明 kind: time；相对时间另带 time_evidence |

声明未测定或不适用使用 `status: unmeasured/not_applicable`、`source: user`，并满足模板允许类别。操作数据不能单独靠预设生成；缺项记录在交互状态，不把 TODO 或模板占位符放进正文。

整理阶段正文时遵循 [记录规则 R-07、R-10](record-rules.md)：不自动追加“未记录”“未提供”等缺项说明，不从未提及推断未执行。明确报告的未执行操作默认省略，仅在属于有依据的关键方法差异或用户明确要求时保留。缺项仅在影响当前操作、计算或必要记录完整性时集中核对。正文省略不改变 operations 的真实执行状态、不删除原始输入与内部依据，也不取消必要分析质控信息及明确声明的未测定、不适用状态。

实验时刻默认按北京时间理解，预览与正式记录正文仅写 `HH:mm`，省略时区标注，例如「铺板完成时间｜14:55」。对“刚刚完成”等相对时间，先提供带时区偏移的 ISO 8601 读取时刻 `time_evidence.read_at` 和 `estimated: true`。省略 `candidate` 时，预览以读取时刻换算出的北京时间作为候选。如相对表述指定了时间差，可提供已按该差值推算的北京时间 `candidate`。通过问答框或编号问题让用户确认或改写，确认后提供 `value` 和 `confirmed: true`。原话、候选及原始读取时刻保存在内部。样本、来源实验、模板版本和计算依据仍保留在各自结构化内容中。

```text
py -3.9 -B scripts/stage_workflow.py --project <项目根> preview --file -
py -3.9 -B scripts/stage_workflow.py --project <项目根> save --file - --preview-hash <预览哈希> --confirmed-by <用户确认依据> [--inventory-hash <已展示清单哈希>]
py -3.9 -B scripts/stage_workflow.py --project <项目根> resume --experiment <已有编号>
```

预览哈希绑定实际记录、状态、样品和模板。预览后有变化须重新展示确认。首次保存才分配新编号；动作日志覆盖本地记录与收据，失败后重放原动作恢复，不重复增加记录轮次。需要恢复中断本地动作时显式调用 `workflow.py --project ... recover`。

计算结果与采用技能内容也绑定预览。首次保存固定实际使用的完整目标技能内容依据，resume 沿用已固定内容。正式记录把计算放在当天的对应实际操作之后，明确标识拟用量。实际操作、日期或归属尚未明确时，已授权计算保存在内部。库存清单以实际用量为依据。记录修改前的完整旧版进入项目根 history，同一动作恢复复用首次历史身份；日历同步或归档内部收据不制造无内容变化历史。

## 样品、分支与更正

- 同一次实验可有不同样品进度，按相同步骤集中询问。普通取用沿原样品，分装沿用原分装规则；模板产生新材料使用独立产物编号。
- 保存实际阶段后，可用 `allocate_id.py product --project ... --date <实际形成日YYYYMMDD> --experiment ... --stage ... --attempt ... --inputs <来源编号...> --material-type <模板产物类型> --operation-id <真实转化ID>` 保留产物身份。数量仍未知，入库另展示清单。
- 产物 create 和来源 consume 的 operation.id/stage/attempt 对应同一真实转化；来源扣减已在历史提交时不再扣一次。不同材料不强加同体积或浓度继承。
- branches 映射阶段到模板允许后继；超出模板的 adjustment 必须有 confirmed: true 和 reason。真实偏离如实记载，不据此推导未提供的实验可行性。
- retry 数组列 sample、stage、reason，生成新尝试，保留原尝试及消耗。correct 需要 reason，保留前后事实；关联下游待复核，不把实际操作撤销为未执行。
- resolve_reviews 数组明确 sample、stage、confirmed: true、reason，重新核对来源及映射字段后解除复核；不能凭继续指令跳过复核。

## 最终结果

手动完成按[状态规则](archive-module.md#完成与重要性)独立保存，不提交结果。在对话中，只有明确提交本次最终结果（例如“实验结果：……”或“整理本次最终结果”）才使用 action: final_results、submission_kind: final。普通讨论、初步数据、单独附件或“结果还没出来”不触发结束。宿主负责识别用户意图，脚本不以包含关键词自动判断。

文字结果 text 须能从 raw_input 追溯；文件先按附件规则归入本实验，保存时回填实际链接。result_scope 覆盖本次明确请求范围，不能静默排除既有未完成请求。缺必要内容则 missing 列明并继续收集。

必要内容实际回填、附件关联完整后，标记对应整理任务完成。执行状态、库存核查、分析和日历待办分别保留，后台保护已保存的材料。

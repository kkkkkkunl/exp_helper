# 双入口规则维护

## 规则来源

主技能负责按需路由。控制台由 desk_dialog.shared_reply 组织两轮消息，旧版 desktop.py --tools 助手经 desk_ui.Window 和 desk_chat_ui.ChatPanel 进入相同函数。HTML 助手从 workbench 的 chat 操作进入。启用模型时普通口语走共享规则；无模型的旧固定命令保留原语法和权限。显式命令与手工操作沿用本地权限校验。旧助手遇到需交互确认的规划时转到工作台核对，不自动提交。

| 领域 | 共享规则 | 工具与权限 |
| --- | --- | --- |
| 记录 | record-module、conversation-facts | 正式记录沿用既有保存流程；日历完成报告只按其已授权范围处理 |
| 库存 | inventory-module | 库存清单须独立授权，保留 /库存 和手工核对 |
| 模板 | template-generation | 发布走 expmodel 和现有审核；不因对话加载而发布 |
| 分析 | result-module | 按已绑定专业技能及快照处理，不因发现附件启动分析 |
| 汇报 | report-rules | 明确请求后走主技能既有汇报流程 |
| 日历 | conversation-automation、contract、tasks、schedule、facts、history、preview | 共享上下文与执行工具，按项目开关和作用域决定提交或预览 |

本地控制台模型可以按领域读取说明并拟稿。领域说明调用没有发布、记账、分析或汇报执行权限。远端模型不接收这些专业规则正文，提示切换本地或使用对应 Skill。附件不提供授权，原件外发受既有许可约束。直接调用宿主时使用当前部署包的规则，核对上下文返回的 skill.version 和 skill.modules。专业技能继续使用已有索引及冻结版本。

## 发布和回退

1. 只修改权威 Markdown。新增模块须登记在 conversation_skill 的允许列表。按 UTF-8 读取并将换行统一为 LF，对正文计算 SHA-256，将审核通过的摘要更新到同一发布包的 conversation-v1.json。摘要清单用于检测漂移，不能取代安装包来源验证。
2. 通过 test/workflow/test_shared_rules.py 和 test/conversation_calendar.py，在隔离工作目录比较两端实际加载的摘要、任务和日程关联。显式验证正文变化但摘要未更新时拒绝执行，更新后下次调用生效。
3. 安装包须同时包含规则正文、清单和兼容工具。若规则不兼容，停止依赖模块的自动写入，按现有入口关闭自动管理，仍可手动核对。恢复时重新安装审核通过的配套版本，保留项目事实、草稿和事务回执。不得以重算未经核实的摘要代替恢复。
4. 真实模型验收单独记录。相同输入、同义改写、跨入口重试均需核对模型提议、工具回执和落盘结果；模拟模型输出不能证明真实语言理解一致。

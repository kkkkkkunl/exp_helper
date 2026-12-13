# 进度驱动规划验收记录

**验收日期为 2026-12-13（北京时间）**。本次验证覆盖 [add-progress-driven-planning](../openspec/changes/add-progress-driven-planning/design.md) 的 **28 项决策**及 **31 个规范场景**。使用本地合成项目、独立登记目录与模拟日程，未调用真实日历。

## 验证结果

| 验证范围 | 结果 | 证据 |
| --- | --- | --- |
| 既有工作流 | **89 项通过**，含阶段暂停、日历、库存、最终结果及归档 | [生命周期日志](../test/artifacts/20261212T160622066085Z/workflow-unittest.log) |
| 记录格式 | **8 项通过** | [记录格式日志](../test/artifacts/20261212T160622066085Z/workflow-record_format_tests.py.log) |
| 工作台、规划与安装等 | **119 项通过**，其中规划专项 **37 项** | [测试明细](../test/artifacts/20261212T160622066085Z/workflow-test_all.py.log) |
| 配置与端到端流程 | 两组通过 | [配置解析](../test/artifacts/20261212T160622066085Z/workflow-yamlish.log)、[端到端](../test/artifacts/20261212T160622066085Z/workflow-e2e.log) |
| Edge 无头界面 | 桌面应用模式、浏览器、静态摘要、日程冲突、勾选、近期安排和终止进度通过 | [界面日志](../test/artifacts/20261212T160622066085Z/labfolio-browser.log) |
| OpenSpec | `openspec validate add-progress-driven-planning --strict` 通过 | [验证记录](../test/artifacts/20261212T160622066085Z/openspec-validation.log) |

### 授权与进度

三项测试均以同一份 **1/5** 预览为起点。每种选择都重复提交一次，核对项目文件未再次变化。（依据为 [test_progress_planning.py](../test/workflow/test_progress_planning.py) 中的 check_scope 和上述测试明细。）

| 回复 | 正式进度 | 实际操作 | 新增步骤与日历 |
| --- | --- | --- | --- |
| 确认 | **2/6（33.3%）** | 已保存 | 已保存 |
| 只存记录 | **2/5（40%）** | 已保存 | 保持原样 |
| 只排期 | **1/6（16.7%）** | 原话与事实均未保存 | 已保存，前置待核实 |

## 决策与用例对应表

依据为[访谈 Q1–Q22](主动规划设计访谈.md)和[设计 Q23–Q28](../openspec/changes/add-progress-driven-planning/design.md)。下表逐项核对日志中的成功结果。默认测试类为 [Planning](../test/workflow/test_progress_planning.py)，Workbench 指 [工作台测试](../test/workflow/test_labfolio.py)。

| 决策 | 验收内容 | 测试方法 | 结果 |
| --- | --- | --- | --- |
| **Q1** | 报告完成即检查 | `test_language`、`test_preview` | 通过 |
| **Q2** | 检查全部余项并突出下一步 | `test_preview`、`test_merge_and_conditions` | 通过 |
| **Q3** | 方案缺项时标明推断 | `test_sources` | 通过 |
| **Q4** | 无保存字样先预览后提交 | `test_language`、`test_preview`、`test_all` | 通过 |
| **Q5** | 独立建议仅在确认后进入待办 | `test_sources`、`test_preview`、`test_all` | 通过 |
| **Q6** | 周末选择最近空闲半天 | `test_busy` | 通过 |
| **Q7** | 区分计划、部分完成及补录 | `test_language`、`test_plan_only_and_preferences` | 通过 |
| **Q8** | 统一确认保存所示事实和计划 | `test_all`、`test_plan_only_and_preferences` | 通过 |
| **Q9** | 新增建议计入分母 | `test_denominator`、`test_accepted_history` | 通过 |
| **Q10** | 对照原时间与建议时间 | `test_delay` | 通过 |
| **Q11** | 数值补充只展示摘要，可展开 | `test_language`、`test_preview` | 通过 |
| **Q12** | 当前指令优先，过滤其他项目历史 | `test_sources` | 通过 |
| **Q13** | 随同核对不单列 | `test_sources` | 通过 |
| **Q14** | 实验内抑制，同义改写和新证据 | `test_preferences`、`test_preview` | 通过 |
| **Q15** | 比例变化、变更依据与历史去重 | `test_accepted_history`、`test_combination_history` | 通过 |
| **Q16** | 限定授权、重选、修改及整份取消 | `test_preview`、`test_record`、`test_schedule` | 通过 |
| **Q17** | 只排期保留未核实条件 | `test_schedule`、`test_plan_binding` | 通过 |
| **Q18** | 逾期保留占位，复访核实 | `test_schedule`、`test_merge_and_conditions` | 通过 |
| **Q19** | 跨项目忙闲、不可读范围及隐私 | `test_busy` | 通过 |
| **Q20** | 正午边界、部分占用和日程合并 | `test_busy`、`test_merge_and_conditions` | 通过 |
| **Q21** | 手工时间保护和单独授权 | `test_delay`、`test_cancellation` | 通过 |
| **Q22** | 本次跳过、长期偏好和撤销 | `test_preferences`、`test_plan_only_and_preferences` | 通过 |
| **Q23** | 延期沿依赖传播，手动拖动保留原联动 | `test_delay`、`Workbench.test_plan_lifecycle`、`Workbench.test_move` | 通过 |
| **Q24** | 固定截止、无空档、循环与未定分支 | `test_deadline_and_cycle` | 通过 |
| **Q25** | 允许和禁止分组，整步完成条件 | `test_groups`、`test_group_commit`、`Workbench.test_sample` | 通过 |
| **Q26** | 提交前占用、步骤与正文变化 | `test_stale`、`test_changed_steps` | 通过 |
| **Q27** | 部分成功、丢失响应、库存去重和重新确认 | `test_recovery`、`test_lost`、`test_inventory_recovery`、`test_recovery_changed`、`test_reconfirm_recovery` | 通过 |
| **Q28** | 关联、另建、疑似重复隔离和近期去重 | `test_matches`、`test_suspected_suggestion`、`test_link_retries`、`test_new_retries`、`test_dashboard_legacy`、`Workbench.test_planning_refresh` | 通过 |

## 规范场景核对

对照[日历增量](../openspec/changes/add-progress-driven-planning/specs/calendar-followup/spec.md)、[记录增量](../openspec/changes/add-progress-driven-planning/specs/experiment-records/spec.md)与[主动规划增量](../openspec/changes/add-progress-driven-planning/specs/progress-planning/spec.md)。同一用例可验证多个场景。

| 模块 | 场景 | 测试方法 | 结果 |
| --- | --- | --- | --- |
| 日历 | 周日上午已有其他项目会议 | `test_busy` | 通过 |
| 日历 | 正午边界与不可读项目 | `test_busy` | 通过 |
| 日历 | 同阶段工作可以合并 | `test_merge_and_conditions` | 通过 |
| 日历 | 到期时仍不清楚整理是否完成 | `test_schedule` | 通过 |
| 日历 | 甲乙两组可分别统计 | `test_groups`、`test_group_commit` | 通过 |
| 日历 | 统计延后一天 | `test_delay` | 通过 |
| 日历 | 手工时间受保护 | `test_delay` | 通过 |
| 日历 | 截止前没有空档 | `test_deadline_and_cycle` | 通过 |
| 日历 | 用户直接拖动 | `Workbench.test_move`、`Workbench.test_plan_lifecycle` | 通过 |
| 日历 | 已有手建图片统计 | `test_matches`、`test_link_retries`、`test_new_retries` | 通过 |
| 日历 | 同一安排从多个来源出现 | `test_dashboard_legacy` | 通过 |
| 记录 | 原输入未说保存 | `test_all` | 通过 |
| 记录 | 只存记录 | `test_record` | 通过 |
| 记录 | 只排期 | `test_schedule` | 通过 |
| 记录 | 修改或取消 | `test_preview` | 通过 |
| 记录 | 计划不产生执行事实 | `test_plan_only_and_preferences` | 通过 |
| 记录 | 周日下午刚被占用 | `test_stale` | 通过 |
| 记录 | 用户在其他入口修改了记录 | `test_stale` | 通过 |
| 记录 | 实验记录已保存但日历写入失败 | `test_recovery`、`test_inventory_recovery` | 通过 |
| 记录 | 写入响应丢失或恢复时出现新安排 | `test_lost`、`test_recovery_changed`、`test_reconfirm_recovery` | 通过 |
| 规划 | 用户只报告完成 | `test_preview`、`test_all` | 通过 |
| 规划 | 表达计划或部分进度 | `test_language`、`test_merge_and_conditions` | 通过 |
| 规划 | 连续补充数据 | `test_language` | 通过 |
| 规划 | 不能定位唯一实验 | `test_identity` | 通过 |
| 规划 | 方案未列出下一步 | `test_sources` | 通过 |
| 规划 | 核对可以同时完成 | `test_sources` | 通过 |
| 规划 | 依据仅来自推断 | `test_sources` | 通过 |
| 规划 | 改写标题和新证据 | `test_preferences` | 通过 |
| 规划 | 临时跳过和长期偏好 | `test_preferences`、`test_plan_only_and_preferences` | 通过 |
| 规划 | 新增待办降低进度比例 | `test_accepted_history` | 通过 |
| 规划 | 调整选择后取消 | `test_preview` | 通过 |

## 交付与验证边界

### 接口兼容性

- 对照在途 **desktop-experiment-manager** 的[实验记录](../openspec/changes/desktop-experiment-manager/specs/experiment-records/spec.md)、[日历](../openspec/changes/desktop-experiment-manager/specs/calendar-followup/spec.md)和[关键步骤](../openspec/changes/desktop-experiment-manager/specs/workbench-steps/spec.md)。继续使用阶段保存、动作回执、项目写入锁和既有待办、日历标识。主动改期与工作台手动拖动分别测试。未修改主规范或归档在途变更。
- 本次交付为源码和隔离部署副本。桌面源码版本为 **1.1.0**，工作流状态为 **v4**，新增规划数据使用独立版本 **1**。（依据为 [desk_update.py](../experiment-workflow/scripts/desk_update.py)、[workflow.py](../experiment-workflow/scripts/workflow.py) 和 [progress_planning.py](../experiment-workflow/scripts/progress_planning.py)。）未重建桌面发行包，未覆盖现有安装。
- `test_installed` 使用隔离部署命令核对 **$exp** 相对入口、主技能及本地脚本，执行标准输入预览和确认，再用删除日历模块的隔离副本验证能力提示及原记录只读续接。另由 `test_no_migration` 验证未知规划版本拒绝写入。现有项目安装目录缺少配套规划脚本，启用时须共同更新主技能和入口。

### 测试范围

- 自然语言语义由宿主提取。测试输入为原话及其结构化分类，验证脚本对分类的处理。未测试真实宿主模型的识别准确率、技能选择器或第三方日历连接。
- 跨项目忙闲使用提交前复查和日历写入前复查。其他项目无跨进程联合锁，发生占用变化时保留已成功部分并重新核对。外部日历成功须另有真实回执。
- 可在仓库根运行 `py -3 -X utf8 -B test/run.py --suite workflow`。界面测试使用已配置 Playwright 的 Node.js 环境运行 `py -3 -X utf8 -B test/labfolio_browser.py`。[回归汇总](../test/artifacts/20261212T160622066085Z/summary.json) 保留各组命令及退出状态。

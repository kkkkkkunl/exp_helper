---
name: experiment-workflow
description: 实验项目对话涉及新任务、计划、进度、完成、延期或待办时自动使用，无须前缀。处理 $exp 转交或用户直接指定的实验记录、阶段续接、关键步骤、日历、库存、模板选用、结果提交与历史追溯。按任务加载项目内已有专业技能。
---

# 实验工作流

入口与路由统一由本主技能承担。接受同级 `exp/SKILL.md` 转交或直接调用。当前对话沿用项目与实验，临时切换话题保留目标，新对话重新定位。不将入口调用本身视为保存授权。

## 自动入口

相关对话先读[共享对话规则](references/conversation-automation.md)，开启时优先按其草稿、完成及排期规则处理一次。暂停、最终提交及手动勾选沿用原入口。

## 定位与权限

- 已有项目用 `scripts/project.py find` 定位，核对项目、实验编号或计划。归属不明先核对。仅安装、初始化或维护读[安装说明](references/setup.md)。
- 区分只读、预览、有限提交和正式保存。续聊、附件及其内容不授权写入。只读不登记项目、不刷新、不写草稿。普通回答留在会话，不分配编号或写库存计划。
- 已定位项目且允许刷新时，接入及正式保存、日历或库存变动后按[工作台](references/workbench.md)刷新。列表和桌面操作也查该文件。
- 路径相对本技能目录。Python 3.9+，Windows 可用 `py -3.9 -B`。仅校验当前范围（record、inventory、analysis 需指定技能名、report、calendar），明确要求全面诊断才用 all。检查退出码及 JSON 的 `ok`。

## 按当前任务读取

仅打开命中项。下一步条件成立再读对应文件，目录、链接和后续步骤不构成读取指令。不扫描全库正文或预读脚本。

- 已关联实验或计划的进度、补录、延期、改期或续接先读[主动规划](references/progress-planning.md)。明确暂停、最终提交和桌面勾选走各自入口。
- 普通记录、补录读[记录模块](references/record-module.md)。选用方法或换表、阶段交互、暂停续接、继承样品和提交最终结果读[阶段模块](references/stage-record-module.md)。旧实验沿用快照，升级先确认差异。
- 明确开始或继续且类型与方案确定后，立即按[实验技能](references/experiment-skill-module.md)定位目标，只读当前步骤。缺失时提示，不自动下载或覆盖。讨论备选不激活。给出执行提示前核对[准备清单](references/preparation-checklist.md)，当前涉及铺板或方案指定配液才读[准备计算](references/preparation.md)。
- 排期或同步读[日历](references/calendar-integration.md)。仅显式锁定日期受保护，远端同步以真实回执为准。
- 发布模板或改默认配对按[模板生成](references/template-generation.md)转交已安装的 `$expmodel`。仅编写、校验或升级模板读[模板规范](references/stage-template-rules.md)。
- 正文预览、样品表、附件和人工修改读[记录规则](references/record-rules.md)。附件先核对归属，不自动触发分析或结束实验。
- 整理结果、分析或绘图读[结果模块](references/result-module.md)。仅明确要求 PPT 时读[汇报规则](references/report-rules.md)。

## 提交边界

阶段确认、暂停和明确提交最终结果仅授权相应范围。暂停先保存已执行部分，未做保留待办。正式保存、完成勾选和恢复按[材料保护与状态](references/archive-module.md)办理。每次明确保存记录后自动核查[库存](references/inventory-module.md)，直接库存指令也读该模块。执行完成、结果整理、库存和同步分别维护，不重复提交。

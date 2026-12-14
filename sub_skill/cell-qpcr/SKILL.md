---
name: cell-qpcr
description: 细胞 RT-qPCR 实验确定后，按当前阶段核对来源、计算 RT 与稀释及三级 mix、校验板位，并交接独立的 qPCR 结果分析；不用于组织提取、病原定量或基因组拷贝数。
version: "1.0.0"
kind: experiment
experiment_types: [cell-qpcr, 细胞RT-qPCR]
metadata:
  version: "1.0.0"
  kind: experiment
---

# 细胞 RT-qPCR

## 启动与范围

仅在用户明确开始或继续且实验类型、模板或方案确定后激活。贴壁细胞→RNA→RT/−RT→SYBR qPCR；允许已有细胞 RNA、cDNA、结果从相应入口进入，登记真实来源，前序操作不补写为本次事实。讨论备选不激活，附件不自动触发分析。

## 按当前任务读取

- 执行、暂停、续接或结果交接时，先查[阶段索引](references/stages.md)，只打开对应条目。已有材料从实际阶段进入。
- 当前步骤需要数值时读[计算契约](references/calculations.md)，输入齐全即算并展示。模板参考值先确认，缺参只阻断依赖项。
- 配液或核对板位时读[计划模型](references/plan.md)，单项计算通过不代表整板通过。
- 安装、配置或交接独立分析时读[接入说明](references/integration.md)。仅核对方法出处和验证范围时读[来源](references/sources.md)。

## 操作边界

沿用主工作流预览与保存授权。计算不扣库存、不生成产物、不修改 completed。续接沿用固定依据，明确升级先展示差异并确认。更正只复核依赖下游，不倒改实际操作和库存。仅明确分析请求或确认方案中的分析任务才解析 qpcr-ddcq。

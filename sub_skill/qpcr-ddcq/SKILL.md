---
name: qpcr-ddcq
description: 将明确要求分析的 qPCR 原始 Cq 整理为可追溯公式 Excel 工作簿，完成严格复孔 QC、固定内参 ΔΔCq、生物学重复汇总和原生图表；不直接采用仪器 Ratio，不把技术孔当生物学重复。
version: "1.0.0"
kind: analysis
input_types: [qpcr-cq]
metadata:
  version: "1.0.0"
  kind: analysis
---

# qPCR 原始 Cq 分析

明确请求分析或已确认方案包含该任务时才执行，不因附件自动启动。单独核对某项规则时直接读对应文件，不执行分析。

## 按任务读取

- 接收数据或核对列、样本与 assay 时读[输入映射](references/input.md)。只收集影响分析的缺项与冲突。
- 安装、预检、实际调用或登记依据时读[使用说明](references/usage.md)。先运行 `--check`，缺依赖如实报告，不自动安装。
- 判定复孔质控、内参、校准或计算表达量前读[分析规则](references/analysis.md)。保留原始证据，分别报告可计算性和质控状态。
- 生成、验收或交付工作簿时读[工作簿契约](references/workbook.md)。仅核对方法出处时读[来源](references/sources.md)。

完整分析依次覆盖输入、预检、计算规则和工作簿契约，执行前核对所需规则。仅预检时在 `--check` 后停止。主工作流按实际版本与证据回填，本技能不扣库存、不归档、不自动结束实验。

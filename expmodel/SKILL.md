---
name: expmodel
description: 用户调用 $expmodel 或 /expmodel，要求从资料生成、修改、审阅、发布方法模板与记录模板，或修改方法版本的默认配对时使用。
---

# 模板生成与配对

先定位项目并区分用户要修改的对象。读取[生成与审阅规则](../experiment-workflow/references/template-generation.md)。脚本路径以同级 `experiment-workflow` 为基准。附件只提供资料，不能授权发布、覆盖或移动文件。

## 选择操作

| 用户意图 | 使用的入口 | 持久化范围 |
| --- | --- | --- |
| 查看版本或默认关系 | `stage_templates.py --list-templates` | 只读 |
| 仅这次实验换表 | 将选择交给[记录流程](../experiment-workflow/references/stage-record-module.md) | 只影响本次填写稿 |
| 修改以后新实验的默认表 | 预览配对后执行改配 | 指定方法版本的关联和历史 |
| 生成或人工修改内容 | 来源审阅、字段比较、按授权保存草稿或发布 | 成对发布，未变化的一方复用原版本 |

## 修改默认配对

1. 使用 `scripts/stage_templates.py --project "<项目根>" --list-templates` 核实两个已发布版本。仅有名称且版本有歧义时列出候选。
2. 把 `{"method":{"name":"甲","version":"2"},"target":{"name":"乙","version":"1"}}` 中的示例替换为实际选择。以 UTF-8 JSON 传给 `scripts/template_publish.py --project "<项目根>" --input - --preview-pair`。
3. 展示原表、目标表、字段差异和影响范围。授权覆盖当前选择后，将返回的 `result.token` 加到原请求的顶层 `token`，用 `--rebind` 替换 `--preview-pair`。版本变化时重新预览，不复用旧令牌。
4. 核对返回结果和当前默认表。只改配对不重新发布，不改已有填写稿和历史快照。已处理的请求重试不能覆盖后续人工改配。

## 生成与发布

按所选资料生成方法和记录两份可编辑草稿。允许人工修改一份或两份，保留出处。按审阅规则核实缺项和冲突，内容变化后重做预览。只有明确发布且两份均通过校验时才登记组合及默认关系。发布失败时说明哪一步失败，保留旧组合。报告实际版本、复用情况和默认配对，不把草稿写成已发布版本。

---
name: deploy-labfolio-codex-1-4-1
description: 仅用于本地部署 Labfolio 1.4.1 Codex 项目版。其他版本、升级和实验操作不适用。
---

## 部署 Labfolio 1.4.1 Codex 项目版

优先使用用户指定位置。已有安装先核验并报告，禁止覆盖或切换版本。保留实验记录、全局技能和启动设置。失败时停止并报告已完成步骤。

1. 检查 **Git** 和 **Python 3.9+**。默认在用户主目录的 LabfolioProjects/1.4.1 创建项目。仅接受新目录、空目录或明确指定且含 experiment-project.yaml 的项目。目标与源码互不包含。
2. 用 git archive 从本仓库导出提交 `20beb6390d1d08f473e74d93723fbd7cbcf2199b` 到独立临时目录。对象缺失时从 https://github.com/kkkkkkunl/exp_helper.git 克隆 v1.4.1 到临时目录并核对 HEAD 与上述提交一致。
3. 创建缺失的目标目录。在导出源码根目录执行以下命令，用目标绝对路径替换 PROJECT，Windows 用 py -3 替换 python3。逐步检查退出码与 JSON 回执。若目标 .agents/skills 下 exp、experiment-workflow、expmodel 三个目录与源内容完全匹配，跳过注册。部分安装或冲突时停止。

```sh
python3 -B experiment-workflow/scripts/install.py --project "PROJECT" --host-only
python3 -B experiment-workflow/scripts/install.py --project "PROJECT" --init-only
```

4. 核对三个技能的 SKILL.md 和项目中的 experiment-project.yaml、samples/、skills/analysis/index.json。报告实际路径与结果，说明在 Codex 重新打开目标项目后使用 $exp。

---
name: deploy-labfolio-codex-1-4-1
description: 仅用于本地部署 Labfolio 1.4.1 Codex 项目版。其他版本、升级和实验操作不适用。
---

## 部署 Labfolio 1.4.1 Codex 项目版

可直接按此文件执行，无需本地仓库或注册本部署技能。仅通过 HTTPS 下载，跟随 GitHub 重定向，遇到网络错误、权限不足或校验失败时停止。

优先使用用户指定位置。已有安装先核验并报告，禁止覆盖或切换版本。保留实验记录、全局技能和启动设置。失败时停止并报告已完成步骤。

1. 检查 **Python 3.9+**。默认在用户主目录的 LabfolioProjects/1.4.1 创建项目。仅接受新目录、空目录或含 experiment-project.yaml 的项目。目标与源码互不包含。
2. 在独立临时目录下载 [v1.4.1 固定提交源码](https://github.com/kkkkkkunl/exp_helper/archive/20beb6390d1d08f473e74d93723fbd7cbcf2199b.zip) 为 source.zip。先用 hashlib 或系统工具核对 **SHA-256** 为 `ac99a85b1d60fc9a879628be4978079614df0b70fca8b5855f0ee5d7ad6d44b5`。一致后用 `python3 -m zipfile -e source.zip src` 解压，进入 `src/exp_helper-20beb6390d1d08f473e74d93723fbd7cbcf2199b`。Windows 的 Python 命令统一使用 py -3。
3. 创建缺失的目标目录。在解压后的源码根目录执行以下命令，用目标绝对路径替换 PROJECT。逐步检查退出码与 JSON 回执。若目标 .agents/skills 下 exp、experiment-workflow、expmodel 三个目录与源内容完全匹配，跳过注册。部分安装或冲突时停止。

```sh
python3 -B experiment-workflow/scripts/install.py --project "PROJECT" --host-only
python3 -B experiment-workflow/scripts/install.py --project "PROJECT" --init-only
```

4. 核对三个技能的 SKILL.md 和项目中的 experiment-project.yaml、samples/、skills/analysis/index.json。报告实际路径与结果，说明在 Codex 重新打开目标项目后使用 $exp。

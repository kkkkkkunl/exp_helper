---
name: deploy-labfolio-codex-1-4-1
description: 部署 Labfolio 1.4.1 对话项目版，并为各版本提供项目级配套技能安装步骤。其他版本、升级和实验操作不适用。
---

## 部署 Labfolio 1.4.1 对话项目版

可直接按此文件执行，无需本地仓库或注册本部署技能。仅通过 HTTPS 下载，跟随 GitHub 重定向，遇到网络错误、权限不足或校验失败时停止。

优先使用用户指定位置。已有安装先核验并报告，禁止覆盖或切换版本。保留实验记录、全局技能和启动设置。失败时停止并报告已完成步骤。

## 项目范围

独立调用时执行全部步骤。其他版本引用本文件时只执行所指章节。先记录用户明确指定的项目绝对路径，否则用当前 Agent 打开的项目根目录。切换工作目录前保存路径。多根工作区无法唯一定位时只询问目标。禁止选择用户主目录、磁盘根目录、全局配置、程序目录、桌面输出目录或临时源码目录。不得按同名文件夹猜测宿主。无写权限时报告失败，不改为全局安装。

| 当前 Agent | AGENT | 相对项目根的技能目录 |
| --- | --- | --- |
| Codex | codex | `.agents/skills/` |
| Claude Code | claude-code | `.claude/skills/` |
| Cursor | cursor | `.cursor/skills/` |

仅使用当前实际宿主对应的一行。未知宿主暂停技能安装。目标必须是独立项目目录，用户指定的新目录可先创建。部署前检查项目和程序目录互不包含，项目内已有文件必须保留。

### 优先复用 Python

在可信目录检查本机 Python，跳过 Windows Store 占位程序及当前项目中的未知可执行文件。Windows 先查 py -3，再查 python3、python；macOS 和 Linux 查 python3、python。也检查下文的专用路径。对候选执行以下探测，接受退出码为 0 的 **Python 3.9+**，保存输出的解释器绝对路径为 PY，跳过解释器安装。旧版本保留不动。

```sh
python3 -I -B -c "import sys,ssl,zipfile; print(sys.executable); sys.exit(0 if sys.version_info[:2] >= (3,9) and sys.version_info.major == 3 else 1)"
```

### 缺少可用解释器时安装专用 Python

用户要求自动安装依赖时直接执行。若用户禁止安装或未授权安装 Python，报告缺失项并暂停。无需管理员权限，不修改 PATH、系统默认解释器或 shell 配置。

1. 检测原生操作系统和 CPU，x64 对应 x86_64，ARM64 对应 aarch64。macOS 注意 Rosetta 转译，Linux 仅支持 glibc。选择下表唯一匹配的 TARGET。缺少 tar、平台不匹配或系统策略阻止执行时停止。
2. 用系统下载工具从 [Astral 独立构建发布页](https://github.com/astral-sh/python-build-standalone/releases/tag/20261215) 获取下列地址的文件。只替换 TARGET，保留 %2B。使用 curl -fL（Windows 用 curl.exe）下载到新临时目录，再用 Get-FileHash、shasum -a 256 或 sha256sum 核对压缩包，完全匹配后才允许解压。

```text
https://github.com/astral-sh/python-build-standalone/releases/download/20261215/cpython-3.12.16%2B20261215-TARGET-install_only.tar.gz
```

| TARGET | SHA-256 |
| --- | --- |
| x86_64-pc-windows-msvc | b5bd28026facbca690b9bd546d98e638a1fa9351298de0896f0d31073c4e7a81 |
| aarch64-pc-windows-msvc | a842b95eceea309be6ab2bafc75c53babf777b8a587ea77d972bca227305e64c |
| x86_64-apple-darwin | b97d29d167d50b9e266b853edfcf8a2ff7923fb063cdf72c7e8f62e4ea9fc2f6 |
| aarch64-apple-darwin | 8f49cf65aeaf5f9e412ba809c8fd298bdd062e51995dcbe68fc566d70495ead4 |
| x86_64-unknown-linux-gnu | bcf13b51a5db1de95ae4e72498c0d46f14dd79a7fee55b58cb7f4166687b9093 |
| aarch64-unknown-linux-gnu | 71bdb4f0109369e12e46517eaf12b0b665164afa7742845e7bca9344ae66e7ae |

3. 在用户主目录下的 `.labfolio/runtimes/3.12.16-TARGET` 安装。先在同一父目录中新建空暂存目录，用 `tar -xzf ARCHIVE -C STAGING` 解压。Windows 检查 python/python.exe，其他平台检查 python/bin/python3。通过上述探测且版本为 3.12.16 后将暂存目录重命名为目标目录，禁止覆盖已有目录。用最终绝对路径重复探测并保存 PY。失败时说明原因，不切换到其他下载源。

## 配套技能安装

以下所有 python3 命令均替换为已验证的 PY 绝对路径，路径加引号，PowerShell 用调用运算符 &。不要依赖 PATH 或 py 启动器。

1. 在独立临时目录下载 [v1.4.1 固定提交源码](https://github.com/kkkkkkunl/exp_helper/archive/20beb6390d1d08f473e74d93723fbd7cbcf2199b.zip) 为 source.zip。先用 hashlib 或系统工具核对 **SHA-256** 为 `ac99a85b1d60fc9a879628be4978079614df0b70fca8b5855f0ee5d7ad6d44b5`。一致后用 `python3 -m zipfile -e source.zip src` 解压，进入 `src/exp_helper-20beb6390d1d08f473e74d93723fbd7cbcf2199b`。
2. 若从本仓库本地执行，将同一仓库的 experiment-workflow/scripts/host_install.py 按 UTF-8、LF 行尾复制到本步骤指定的位置并校验。远程执行时从 [项目安装器](https://raw.githubusercontent.com/kkkkkkunl/exp_helper/39f0dd1b19bd497174fff8dbc8ca8ae689ff4ffd/experiment-workflow/scripts/host_install.py) 原样下载到刚解压的源码根目录，命名为 `project_host.py`，与 exp、experiment-workflow、expmodel 三个文件夹同级。该文件 SHA-256 必须为 `fd0d3fdfc923198ccabc5464d2f99d7596a91f916231fdc1f73f0e65880bdd9f`。下载失败或摘要不符时停止，禁止运行未核验代码。若调用方已取得上述校验通过的源码，复用同一副本。
3. 在该源码根目录执行下列命令，将 PY、PROJECT、AGENT 分别替换成解释器绝对路径、项目绝对路径和宿主参数。只安装 **exp、experiment-workflow、expmodel** 三个完整目录。禁止使用 --user、全局技能安装器或向其他 Agent 同步。

```sh
"PY" -I -B project_host.py --project "PROJECT" --agent AGENT
```

4. 仅在退出码为 0、JSON 的 ok 为 true、scope 为 project、agent 和 project 与目标一致且 skills 三条路径及 SKILL.md 均核实后报告成功。reused 为 true 表示同版已存在。部分安装、内容冲突或重定向时保留原件，禁止覆盖、删除或提升为全局安装。分别报告应用、技能和项目初始化结果。提示重新打开项目检查入口，未实际检查宿主选择器时不得宣称已被识别。

## 对话项目初始化

仅独立部署对话项目版时，在技能成功后执行。已有 experiment-project.yaml 时保留原配置。用同一解释器和项目路径执行以下命令。

```sh
"PY" -B experiment-workflow/scripts/install.py --project "PROJECT" --init-only
```

核对退出码、JSON 的 ok 和 project，并按配置检查项目文件、样品目录和分析索引。报告 Python 来源、版本和路径。不得将初始化回执当作技能安装凭证。

---
name: deploy-labfolio-mac-html-1-4-1
description: 仅用于本地部署 Labfolio 1.4.1 macOS HTML 预览版。其他版本、升级和实验操作不适用。
---

## 部署 Labfolio 1.4.1 macOS HTML 预览版

可直接按此文件执行，无需本地仓库或注册本部署技能。仅通过 HTTPS 下载，跟随 GitHub 重定向，遇到网络错误、权限不足或校验失败时停止。

本地执行优先读取同版本同级 deploy-labfolio-codex-1-4-1/SKILL.md，远程执行读取[共享项目部署说明](https://raw.githubusercontent.com/kkkkkkunl/exp_helper/50e5db073a523f6a5751f048a7374604de23b46a/.agents/skills/deploy-labfolio-codex-1-4-1/SKILL.md)，先按「项目范围」确定当前 Agent 和目标项目，保存项目绝对路径。程序目录与项目目录分别处理。已有同版程序且核验通过时跳过程序安装，仍须安装或核验配套技能。遇到程序冲突时禁止覆盖或切换版本。保留实验记录、全局技能和启动设置。失败时停止并报告已完成步骤。

要求 **macOS 13+**。用 sysctl -n hw.optional.arm64 检查硬件，值为 1 选 arm64，确认 Intel 后选 x86_64。预览版未完成真机验收、签名和公证。
从下表选取与系统匹配的唯一文件，将文件名追加到 `https://github.com/kkkkkkunl/exp_helper/releases/download/v1.4.1/`，下载到独立临时目录。执行或解压前必须核对以下 **SHA-256**，不匹配立即停止。

```text
a023cd823b70c63fb55b9d0b6aafe183ef0307ea1da3a07d74259004f537a033  Labfolio-1.4.1-macOS-arm64-html.zip
6027c31f0655c9928f6fa6364fd83dc8bf20c35f49f61edcd525d305c8b28d35  Labfolio-1.4.1-macOS-x86_64-html.zip
```

用 ditto -x -k 解压至新临时目录，将完整的 Labfolio HTML.app 复制到 ~/Applications/Labfolio-1.4.1/ 下。核验 Contents/Info.plist 版本、Contents/MacOS 主程序执行权限和 Contents/Resources 下的 python/bin/python3.12 与 app/scripts/workbench.py。保留隔离属性和系统安全设置。报告版本、程序绝对路径和核验结果。未验证启动时明确说明。

## 同步安装配套技能

用已核验应用内的 `Contents/Resources/python/bin/python3.12` 作为 PY，执行共享说明的「配套技能安装」。下载对应 v1.4.1 技能源并安装到上述项目，不执行「对话项目初始化」。若程序已就绪但技能失败，报告部分完成及失败原因，重试时复用同版程序。

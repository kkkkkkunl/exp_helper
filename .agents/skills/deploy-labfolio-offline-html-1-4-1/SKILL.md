---
name: deploy-labfolio-offline-html-1-4-1
description: 在桌面生成 Labfolio 1.4.1 免安装单文件 HTML 离线摘要。适用于不安装软件、只创建桌面 HTM 或 HTML 的请求。
---

## 生成桌面离线工作台

直接执行，无需克隆仓库。在项目中安装配套技能，并向桌面交付 **实验工作台.html**。不安装桌面应用或持久化运行环境，不启用本机连接、服务或登录启动项，不写入实验记录，不上传项目数据。

### 选择项目和桌面

1. 本地执行优先读取同版本同级 deploy-labfolio-codex-1-4-1/SKILL.md，远程执行读取[共享项目部署说明](https://raw.githubusercontent.com/kkkkkkunl/exp_helper/50e5db073a523f6a5751f048a7374604de23b46a/.agents/skills/deploy-labfolio-codex-1-4-1/SKILL.md)，先按「项目范围」确定当前 Agent 和目标项目，保存项目绝对路径。仅当该项目含 experiment-project.yaml 时将它接入摘要，否则只为该项目安装技能并生成空白页。禁止初始化或搜索其他项目。
2. 定位当前用户真实桌面。Windows 使用 [Environment]::GetFolderPath('DesktopDirectory')，macOS 使用用户桌面，Linux 使用 xdg-user-dir DESKTOP。核对目录存在、可写且不是用户主目录。无法确定时暂停。若目标已存在，默认另存为带时间戳的新文件，保留原件。

### 临时生成

1. 新建独立临时目录。复用共享说明的解释器探测步骤。若缺少可用 Python，仅按其中的平台表在临时目录下载、校验并解压独立 Python。不得持久安装、修改 PATH 或登录设置。
2. 使用该解释器执行共享说明的「配套技能安装」，保留校验过的解压源码供下一步使用。若技能已安装，继续生成页面。禁止执行「对话项目初始化」。
3. 在解压后的源码根目录执行下列命令。用解释器绝对路径替换 PY，PowerShell 加调用运算符 &。HOME_TMP 必须是本次临时目录中的全新子目录，PROJECT 是项目绝对路径。空白页省略 --project 及其值。始终保留 --home 以隔离本机配置。

```sh
"PY" -B experiment-workflow/scripts/workbench.py refresh --home "HOME_TMP" --project "PROJECT" --quiet
```

4. 检查退出码、JSON 回执 html、projects 和摘要生成错误。项目数应为 1，空白页应为 0。确认 html 指向临时目录中的非空文件且含 labfolio:1 标记。仅将该文件以不覆盖方式复制到桌面，核对两份 SHA-256。只清理本次创建的临时文件，保留用户资料。
5. 报告桌面文件绝对路径、实际项目数及核验结果。说明这是只读快照，双击用浏览器查看，数据变更后须重新生成。空白页明确标注未接入项目。

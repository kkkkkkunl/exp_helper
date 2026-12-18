---
name: deploy-labfolio-offline-html-1-4-1
description: 在桌面生成 Labfolio 1.4.1 免安装单文件 HTML 离线摘要。适用于不安装软件、只创建桌面 HTM 或 HTML 的请求。
---

## 生成桌面离线工作台

直接执行，无需克隆仓库。仅交付 **实验工作台.html**。不安装应用、技能或持久化运行环境，不启用本机连接、服务或登录启动项，不写入实验记录，不上传项目数据。

### 选择项目和桌面

1. 优先使用用户指定的项目，否则使用当前目录或最近上级中含 experiment-project.yaml 的项目。若未找到，再检查用户主目录 LabfolioProjects/1.4.1。未指定且没有项目时生成空白页，不创建项目。指定的项目无效时报告错误，不能以空白页代替。
2. 定位当前用户真实桌面。Windows 使用 [Environment]::GetFolderPath('DesktopDirectory')，macOS 使用用户桌面，Linux 使用 xdg-user-dir DESKTOP。核对目录存在、可写且不是用户主目录。无法确定时暂停。若目标已存在，默认另存为带时间戳的新文件，保留原件。

### 临时生成

1. 新建独立临时目录。读取[固定版本运行环境说明](https://raw.githubusercontent.com/kkkkkkunl/exp_helper/d5f1ecb24784f72a903bf67154fab62cc8a46705/.agents/skills/deploy-labfolio-codex-1-4-1/SKILL.md)，仅复用解释器探测、平台包地址与 SHA-256 表，以及固定源码 ZIP 地址与校验值。忽略其中的持久安装、项目初始化和技能注册步骤。
2. 优先使用可用的 **Python 3.9+**。缺失时仅将匹配的独立 Python 下载、校验、解压到临时目录，直接调用其中的解释器。禁止写入用户运行时目录或修改 PATH。下载并核验源码 ZIP，解压到临时目录。任何校验失败均停止。
3. 在解压后的源码根目录执行下列命令。用解释器绝对路径替换 PY，PowerShell 加调用运算符 &。HOME_TMP 必须是本次临时目录中的全新子目录，PROJECT 是项目绝对路径。空白页省略 --project 及其值。始终保留 --home 以隔离本机配置。

```sh
"PY" -B experiment-workflow/scripts/workbench.py refresh --home "HOME_TMP" --project "PROJECT" --quiet
```

4. 检查退出码、JSON 回执 html、projects 和摘要生成错误。项目数应为 1，空白页应为 0。确认 html 指向临时目录中的非空文件且含 labfolio:1 标记。仅将该文件以不覆盖方式复制到桌面，核对两份 SHA-256。只清理本次创建的临时文件，保留用户资料。
5. 报告桌面文件绝对路径、实际项目数及核验结果。说明这是只读快照，双击用浏览器查看，数据变更后须重新生成。空白页明确标注未接入项目。

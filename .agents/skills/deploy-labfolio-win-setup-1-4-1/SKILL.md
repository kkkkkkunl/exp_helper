---
name: deploy-labfolio-win-setup-1-4-1
description: 仅用于本地部署 Labfolio 1.4.1 Windows 安装版。其他版本、升级和实验操作不适用。
---

## 部署 Labfolio 1.4.1 Windows 安装版

优先使用用户指定位置。已有安装先核验并报告，禁止覆盖或切换版本。保留实验记录、全局技能和启动设置。失败时停止并报告已完成步骤。

要求 **Windows x64**。
先查找仓库 dist/desktop-1.4.1/ 中的对应文件。缺失时将文件名拼接到 https://github.com/kkkkkkunl/exp_helper/releases/download/v1.4.1/ 并下载到独立临时目录。执行或解压前必须核对以下 **SHA-256**，不匹配立即停止。

```text
c95b55e0155ae6550cf88cd04179614f8a29a45d2d0cd00687aec4665b85cbdf  ExperimentDesk-setup.exe
```

默认目标为 %LOCALAPPDATA%\Labfolio\1.4.1\setup。先创建父目录，目标目录必须不存在。用 PowerShell 调用已核验的安装器，传入 --install-to 和目标绝对路径两个参数，等待退出码 0 并检查目标目录内的实验工作台.lnk。检查目标下的 ExperimentDesk.exe、runtime/python.exe、app/scripts/workbench.py 和 release.json 中的版本 1.4.1。报告版本、程序绝对路径和核验结果。未验证启动时明确说明。

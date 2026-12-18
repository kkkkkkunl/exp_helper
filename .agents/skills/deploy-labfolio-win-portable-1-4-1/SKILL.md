---
name: deploy-labfolio-win-portable-1-4-1
description: 仅用于本地部署 Labfolio 1.4.1 Windows 便携版。其他版本、升级和实验操作不适用。
---

## 部署 Labfolio 1.4.1 Windows 便携版

优先使用用户指定位置。已有安装先核验并报告，禁止覆盖或切换版本。保留实验记录、全局技能和启动设置。失败时停止并报告已完成步骤。

要求 **Windows x64**。
先查找仓库 dist/desktop-1.4.1/ 中的对应文件。缺失时将文件名拼接到 https://github.com/kkkkkkunl/exp_helper/releases/download/v1.4.1/ 并下载到独立临时目录。执行或解压前必须核对以下 **SHA-256**，不匹配立即停止。

```text
8c3420bad945e4fd0eefeee092c6be2ebb5f0e4513a7ecdd1ccbd7a4a8cab0c9  ExperimentDesk-portable.zip
```

默认目标为 %LOCALAPPDATA%\Labfolio\1.4.1\portable。先创建父目录，目标目录必须不存在。用 Expand-Archive -LiteralPath 将整个 ZIP 解压到目标目录。检查目标下的 ExperimentDesk.exe、runtime/python.exe、app/scripts/workbench.py 和 release.json 中的版本 1.4.1。报告版本、程序绝对路径和核验结果。未验证启动时明确说明。

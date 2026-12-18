---
name: deploy-labfolio-mac-html-1-4-1
description: 仅用于本地部署 Labfolio 1.4.1 macOS HTML 预览版。其他版本、升级和实验操作不适用。
---

## 部署 Labfolio 1.4.1 macOS HTML 预览版

可直接按此文件执行，无需本地仓库或注册本部署技能。仅通过 HTTPS 下载，跟随 GitHub 重定向，遇到网络错误、权限不足或校验失败时停止。

优先使用用户指定位置。已有安装先核验并报告，禁止覆盖或切换版本。保留实验记录、全局技能和启动设置。失败时停止并报告已完成步骤。

要求 **macOS 13+**。用 sysctl -n hw.optional.arm64 检查硬件，值为 1 选 arm64，确认 Intel 后选 x86_64。预览版未完成真机验收、签名和公证。
从下表选取与系统匹配的唯一文件，将文件名追加到 `https://github.com/kkkkkkunl/exp_helper/releases/download/v1.4.1/`，下载到独立临时目录。执行或解压前必须核对以下 **SHA-256**，不匹配立即停止。

```text
a023cd823b70c63fb55b9d0b6aafe183ef0307ea1da3a07d74259004f537a033  Labfolio-1.4.1-macOS-arm64-html.zip
6027c31f0655c9928f6fa6364fd83dc8bf20c35f49f61edcd525d305c8b28d35  Labfolio-1.4.1-macOS-x86_64-html.zip
```

用 ditto -x -k 解压至新临时目录，将完整的 Labfolio HTML.app 复制到 ~/Applications/Labfolio-1.4.1/ 下。核验 Contents/Info.plist 版本、Contents/MacOS 主程序执行权限和 Contents/Resources 下的 python/bin/python3.12 与 app/scripts/workbench.py。保留隔离属性和系统安全设置。报告版本、程序绝对路径和核验结果。未验证启动时明确说明。

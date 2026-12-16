# Labfolio 1.4.1 · Mac 预览版

**本地预览包**以 macOS 13 及以上版本为目标，内置 Python 和 PyObjC。当前应用未使用 Developer ID 签名，未完成 Apple 公证及 Mac 真机验收。系统可能阻止打开。请保留系统安全设置，正式部署前需验证并签名。（参见 [Apple 公证说明](https://developer.apple.com/documentation/security/notarizing-macos-software-before-distribution)）

## 选择安装包

从苹果菜单打开“关于本机”。按芯片选择一行，再按使用方式选择一列。**两个应用均可单独使用**，不需要同时安装。

| 本机芯片 | 独立窗口 | 浏览器与 HTML |
| --- | --- | --- |
| **Apple Silicon**（M 系列） | Labfolio-1.4.1-macOS-arm64-desktop.zip | Labfolio-1.4.1-macOS-arm64-html.zip |
| **Intel** | Labfolio-1.4.1-macOS-x86_64-desktop.zip | Labfolio-1.4.1-macOS-x86_64-html.zip |

1. 解压后将 **Labfolio.app** 或 **Labfolio HTML.app** 移入“应用程序”，再双击打开。前者使用独立窗口，窗口组件不可用时回退到浏览器。后者直接打开默认浏览器。
2. 在“设置”打开包含 `experiment-project.yaml` 的项目，或选择空文件夹创建演练项目。项目与备份放在应用之外。切换电脑时需核对项目配置中的本地路径和共享库位置。
3. 两种入口共用 **~/Library/Application Support/Labfolio** 下的本机配置和草稿。模型密钥与连接私钥使用系统钥匙串。无需配置模型即可手动查看、编辑和保存。使用 **⌘S** 保存、**⌘K** 搜索、**⌘Enter** 发送助手消息。

## 日常使用 HTML

- 启动时允许访问桌面，工作台生成 **~/Desktop/实验工作台.html**。页面根据本机项目生成，包含项目摘要和文件路径，不宜转发。遇到同名非工作台文件或桌面不可写时，在设置中改用可写的摘要目录。
- 同意登录连接后，当前用户的 **LaunchAgent** 负责启动本机连接组件。首次双击 HTML 后，核对本机授权窗口和浏览器中的配对码，再选择允许。拒绝连接、服务未启动或浏览器阻止本机访问时，HTML 只显示摘要。此时重新打开应用仍可编辑。
- 在设置中停用连接会保留配对，移除连接会清除浏览器授权。更换或移动应用前先停用，随后从新位置启动并重新启用。卸载前先移除连接，再移走应用。项目和个人设置保留。
- 程序更新使用对应架构的 Mac 应用包。工作台只检查 Skill 更新。自定义 PowerPoint 模板仍依赖 Windows Office，Mac 可导出默认演示文稿。高级工具内可用文件选择器添加附件。

## 从源码构建

在仓库根目录执行 `python3 -B experiment-workflow/scripts/build_macos.py --fetch`。脚本对照固定的 SHA-256 校验 [Astral Python 运行时](https://github.com/astral-sh/python-build-standalone/releases/tag/20261215)和 [PyObjC 组件](https://pyobjc.readthedocs.io/en/latest/install.html)。依赖位于 `dist/macos-deps`，缓存完整后可省略 `--fetch`。压缩包及校验表输出到 `dist/macos`。在该目录执行 `shasum -a 256 -c SHA256SUMS.txt` 核对文件。

## 真机验收

1. 在两类 Mac 上分别启动两个应用。用空目录创建演练项目，关闭模型连接，在桌面端保存合成记录并在浏览器核对，随后反向修改。检查只读项目拒写、快捷键、附件选择、访达定位和 A4 PDF。
2. 分别检查拒绝登录连接、首次配对、退出并重新登录、浏览器重连、停用和移除后的状态。核对 HTML 不含正文、草稿、配对密钥和会话令牌。
3. 检查桌面访问被拒、钥匙串锁定、应用被移动和浏览器限制本机访问时的提示。记录系统版本、芯片、浏览器及真实结果。

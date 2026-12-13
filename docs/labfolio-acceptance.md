# Labfolio 1.1.0 验收记录

**2026-12-12** 在 Windows x64 开发机上，用 **Python 3.9.10**、**Microsoft Edge 158.0.4370.61** 和隔离合成项目进行验收。[任务清单](../openspec/changes/desktop-experiment-manager/tasks.md)中的 **9.1** 仍需无开发环境的独立系统。此前版本的验证参见[原桌面验收记录](desktop-acceptance.md)。

## 发行文件

在项目根的 `dist/desktop` 下使用以下两个文件。安装版和便携版均未签名。旧版包另存于 `dist/desktop/0.9.0`。已有的解压目录未更新，应把新版压缩包解到新目录。启动、迁移与恢复步骤见[工作台使用说明](../experiment-workflow/references/desktop-guide.md)。

| 文件 | 字节数 | SHA-256 |
| --- | ---: | --- |
| ExperimentDesk-setup.exe | 14,230,528 | `487dbca662e43d4e11f6881b6fc802fbea25edfcea75ae1b4c096e92170a9218` |
| ExperimentDesk-portable.zip | 14,221,799 | `23757ff563f5fc5fac95616036713ab369638d52be86d717fb1ec56ffb39eec2` |

来源为本次构建输出与 PowerShell `Get-FileHash` 复核。便携包 `release.json` 标识版本 1.1.0、状态版本 4。包内 60 份脚本和静态资源与工作副本逐字节一致。安装和解压后按 `program.sha256` 核验程序文件。

## 验收范围

| 任务 | 通过的场景 | 验证边界 |
| --- | --- | --- |
| 11.2 | Edge 应用窗口直接进入 HTML 首页和设置，浏览器共用同名项目清单、布局入口和启动偏好，助手入口限桌面 | Playwright 无头窗口，未调用真实模型 |
| 11.3 | Skill 脚本独立生成单页、快捷方式与本机启动器。第二个项目增量刷新，隐藏正文和令牌。断开、身份不符、重连、解除关联和原件链接均检查 | 系统打开调用被拦截，桌面重定向到临时目录。另用 Edge 实际打开静态文件和本机编辑 |
| 12.1 | 三视图、位置保留、重载恢复、Ctrl+S、外部刷新、合并与再次发生冲突 | 使用脚本模拟外部文件变动，未接入网盘账号 |
| 12.2 | 按旧指南构造含 YAML、Meta Bind、图片、相邻宽表、颜色与公式的模板，核验两份工作簿独立刷新、MarkCalc 和未知语法保留 | 合成兼容样例。工作簿由测试程序更新，拦截系统打开请求核对目标，未实际运行 Excel 或 Obsidian 插件 |
| 12.3 | 模板拆解、手工调整、首次保存关联、暂停、独立事项、拆分合回、顺延和提前，冲突可见 | 本地日历，未向外部日历发送请求 |
| 12.4 | 6 完成加 4 待处理、6 完成加 4 废弃、全无效、跨项目处置、失败重试和撤销。终止后日历、待办与摘要仍为 3/5、60%。100% 不自动归档 | 使用共享合成库存，未写入真实项目 |
| 13.1 | 测试目录检查及 8 组回归全部通过，另验 Edge 交互 | 统一回归与浏览器验证分开执行 |
| 13.2、9.1 | 安装到临时自定义目录、解压、包内运行时隔离启动、加载 HTML、新建及重开记录、核验快捷方式文件、卸载后保留项目与备份测试文件 | 使用开发机的静默安装测试路径，快捷方式在临时目录。未验收干净系统的图形安装、实际桌面快捷方式与双击启动 |

依据为[统一回归结果](../test/artifacts/20261212T140925343737Z/summary.json)、[工作台用例](../test/workflow/test_labfolio.py)、[浏览器日志](../test/artifacts/20261212T140925343737Z/labfolio-browser.log)及[发行验证日志](../test/artifacts/20261212T140925343737Z/desktop-release.log)。测试、构建产物和当前变更清单按仓库忽略规则保留在本机。

### 复现

在仓库根运行。浏览器用例需要 Node 能解析 Playwright，并已安装 Edge。构建需要 Python 3.9、Tcl/Tk 及 .NET Framework 4.x 的 C# 编译器。重新构建可能改变二进制文件哈希。

```powershell
openspec validate desktop-experiment-manager --strict
py -3.9 -B test/run.py --check-layout
py -3.9 -B test/run.py
py -3.9 -B test/labfolio_browser.py
py -3.9 -B experiment-workflow/scripts/build_desktop.py
py -3.9 -B test/desktop_release.py
```

### 9.1 的剩余验收

1. 在未装开发工具和 Python 的 Windows x64 系统上记录系统与浏览器版本，离线核对上述两个文件的哈希。
2. 分别在新目录解压便携包、通过安装向导选择自定义位置。双击便携版主程序和安装生成的默认桌面快捷方式，核对首页和设置。
3. 建立中文路径的合成项目，保存记录、附件和独立快照。记录原件、备份哈希，退出应用后重新打开并核对实验编号。
4. 通过卸载向导移除安装版，核对快捷方式移除，项目与备份哈希保持一致，便携版仍能打开原记录。保留环境及操作证据后再核销 9.1。


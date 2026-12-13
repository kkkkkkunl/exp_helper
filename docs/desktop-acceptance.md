# 桌面实验工作台验收记录

2026-12-12，Windows、Python 3.9。由仓库根运行 `py -3.9 -B experiment-workflow/scripts/desktop.py`。桌面依赖 Tk，原命令行无需图形模块。

## 日历

本地日程保存在项目状态目录的 agenda.json 中。半天安排没有默认时刻。桌面选外部连接后，宿主负责认证，核对目标日历及创建、读取、查找、更新四项能力，再用 calendar_bridge.configure 登记。桌面不会在后台登录或轮询。由宿主调用 desk_calendar.py PROJECT EVENT，按返回的 operation 实际调用日历工具。将 request_id、实际工具调用标识、ok 和对应查询结果通过 --receipt FILE 交回。读取和写入回执的 event 需要 id、body 和按项目时区表示的 timing。出现 conflict 时展示双方时刻，再按选择传 --decision local 或 remote。未收到确定写入结果时保留待核对状态。

| 范围 | 证据与结果 |
| --- | --- |
| 无宿主 | test/workflow/test_desktop.py 的 test_agenda 核对日周月、跨日、半天、离线事项、计划重开和实验关联 |
| 模拟 Outlook / Google | test_host 覆盖查重、创建超时、读取、保留人工改期、双边冲突及按选择更新同一事件 |
| 真实 Outlook | 经授权在默认“日历”使用唯一标题 ExperimentDesk QA 20261212-a07。自然语言搜索报内部错误，改用精确标题过滤，写入前 0 条。2026-12-15 北京时间 10:00–10:10 创建，无参会人、无提醒、空闲。按同一 ID 改到 10:15–10:25，回读 UTC 02:15–02:25，协议状态 synced。删除后同标题 0 条。宿主在会话中转接，测试脚本为 test/outlook_acceptance.py。宿主未返回独立调用编号，测试使用操作关联标识。 |
| 真实 Google | 未授权写入，未验收 |

回归入口为 `py -3.9 -B test/run.py --suite workflow`。测试依赖与临时项目均置于 test/。请勿在生产项目运行隔离验收脚本。

## 发行证据与复测

工作副本版本 0.9.0，Windows x64。安装、迁移、恢复和限制见[桌面使用说明](../experiment-workflow/references/desktop-guide.md)。本次制品未经代码签名。文件位于 dist/desktop。

| 文件 | 字节 | SHA-256 |
| --- | ---: | --- |
| ExperimentDesk-portable.zip | 14164818 | `9118dfa268212585d83a47cde81ff2ee1e7536deb23d75a8eb558706103c4fcb` |
| ExperimentDesk-setup.exe | 14173696 | `95c90a3e960d447d5c56fb14683e42ac4413bc945dcffab462399f7904d45cb0` |

| 规范 | 本次已验 | 边界及剩余风险 |
| --- | --- | --- |
| desktop-workspace | 三条样例统计 3/1/1/2，旧状态和未来状态，中文项目、可删索引、缩放、双项目标签、重启布局 | 窗口用 Tk，界面验收以自动化控件测试为主 |
| experiment-records | 同秒分配及重放，独立草稿，合并冲突和过期预览，旧布局和自定义属性，附件删除中断、重连 | 排版视图支持部分 Markdown，复杂表格和扩展语法保留源码。未对所有 Windows 拖放来源做人工测试 |
| lifecycle-archiving | 历史恢复、独立勾选、暂停、证据变化、待库存核查及归档一次 | 以隔离项目验收，未接触正式实验 |
| calendar-followup | 见上方日历明细 | 桌面经宿主协议交接，真实 Google 未验 |
| sample-inventory | 跨项目来源、独立单、已记账关联、批次与容器、孔位、余额、导入验证、五次写入中断 | 共享库按单机本地锁协调，未验证跨设备并发。资料细项使用 JSON，Excel 读取首张工作表 |
| experiment-template-generation | 阻断项拒绝、与原工作流共用发布、选择旧版和保留已固定快照，技能索引哈希及失效提示 | 仅登记的本地技能可查，未操作用户已部署技能 |
| desktop-assistant | 模拟传输检查禁用、禁止远端回退、历史与附件外发限制、取消、过期库存清单及六类操作回执 | 未用真实模型或个人密钥。操作基于输入框明确命令和受支持的自然语言排期句式。未授权模型自行解释任意文本或附件执行操作 |
| results-analysis-reporting | 两项目批量导出，80 行表格、1500×2050 图片、隐藏属性、原图字节、指定版本 PPT 及无结论页，A4 多页 PDF | 已核对文件结构，未做实体打印或 Microsoft Office 人工打开检查。系统拒绝 Office COM，不依赖 COM 的默认输出通过，项目自定义 PowerPoint 模板路径未验 |
| desktop-recovery | 损坏快照、磁盘不足、回收站目标冲突、隔离恢复、迁移回退、网盘占位与冲突模拟、版本校验失败保留原件、两种制品自带运行时 | 无干净系统或 Windows 沙盒。安装测试在当前开发机的临时目录，快捷方式创建在该目录，未写用户桌面。真实第三方网盘、干净系统桌面入口、实际安装向导交互待验 |

### 复现

在 Windows x64 仓库根执行。构建使用 Python 3.9、内置 Tk、.NET Framework 4.x C# 编译器，重新编译的文件哈希可能不同。统一测试使用 test/deps 下的已有测试依赖及 Node。

```powershell
openspec validate desktop-experiment-manager --strict
py -3.9 -B test/run.py --check-layout
py -3.9 -B test/run.py
py -3.9 -B test/desktop_office.py
py -3.9 -B experiment-workflow/scripts/build_desktop.py
py -3.9 -B test/desktop_release.py
```

八组统一回归全部通过，记录见 test/artifacts/20261212T094123296138Z/summary.json。workflow-unittest 89 项、记录格式 8 项、workflow-test_all 68 项（其中桌面 27 项）、YAML 与端到端检查、cell-qpcr 5 项、qpcr-ddcq 10 项、JavaScript 入口均通过。另行运行导出测试和发行测试通过。目录 test、dist 与 openspec/changes 受仓库忽略规则控制，仅存在于当前工作副本。

联合验收 test_offline_and_assisted 在隔离项目中串联计划、首次确认、外部修改、最终结果、共享用量、清单核验和快照还原。两个项目各取用一个单位后余量由 8 降至 6。第二条路径启用模拟模型和助手命令。未向真实模型发送数据。

### 干净系统待验

使用未安装开发工具和 Python 的 Windows x64 测试机，断网并校验上方文件哈希。分别解压与通过安装向导选择独立目录，从程序文件和默认桌面快捷方式启动。新建含中文路径项目，保存测试记录，重开核对编号和附件。将独立快照放在程序目录外，卸载后核对项目与备份哈希，再用便携版重开。保留环境版本和运行记录，完成后再核销 9.1。

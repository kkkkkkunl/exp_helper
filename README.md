# Labfolio 1.3.0 源码快照

本标签从 [1.3.0 正式发行包](https://github.com/kkkkkkunl/exp_helper/releases/tag/v1.3.0) 恢复桌面程序的脚本、网页资源和内置模板。安装包内嵌相同的便携包。构建脚本、C# 源文件和包外资料取自提交 3961651。包外资料可能描述后续功能，版本验收范围见 [1.3.0 验收记录](docs/labfolio-1.3-acceptance.md)。

## Windows x64 快速使用

运行安装程序并从快捷方式启动，或完整解压便携包后运行 `ExperimentDesk.exe`。在设置中选择项目，将数据放在程序目录之外。

## 从源码构建

在带有 Python 3.9 和 .NET Framework 4.x 编译器的 Windows x64 环境中，从仓库根目录运行 `py -3.9 -B experiment-workflow/scripts/build_desktop.py`。产物位于 `dist/desktop`。

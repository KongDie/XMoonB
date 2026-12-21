# XMoonB 3.0 Preview 1 · NeoX 启动包

适用于允许本地原生模组的 Windows x64 NeoX 宿主。运行包内置 XMoonB 运行库，默认不安装任何模组。游戏使用自己的解释器，纯原生模式无需 Python。无需安装 Visual Studio。

## 安装和验证

1. 关闭游戏。在能够加载本地 `version.dll` 的游戏主程序目录解压运行包。保留目录层级。如果已有同名 DLL，先确认其用途并备份，避免覆盖其他加载器或游戏文件。不要修改 Windows 系统目录。
2. 把可信的 XMoonB x64 模组放入 `XMoonB\plugin` 直属目录。启动游戏，检查 `XMoonB\LogOutput.log`。日志每次启动重写。空目录时应看到 `[boot] ready 0/0`。状态为 `active` 的插件已进入运行阶段。
3. 可选的 `neox.hello.xmb.dll.zip` 解压到 `XMoonB` 内。检查日志里是否有 `[neox.hello] ready:` 和 `[neox.hello] first update`。后者说明宿主已实际调度模组。验证后可移走此插件。
4. 关闭游戏后编辑 `XMoonB\config\disabled.txt`，每行填写一个要停用的插件 ID。设置 `loader.ini` 的 `Enabled=0` 可关闭全部模组。完全卸载时只移走本包的 `version.dll` 和 `XMoonB` 目录，保留需要的配置备份。

```text
Game.exe
version.dll
XMoonB/
    loader.ini
    README.md
    plugin/
        neox.hello.xmb.dll  可选示例
        ...
    config/             首次启动生成
    LogOutput.log       启动日志
```

## 配置引擎就绪条件

`loader.ini` 使用 Windows INI 格式。英文参数用 ASCII，含非 ASCII 文件名时建议使用带 BOM 的 UTF-16 LE。引擎文件名来自宿主提供的信息。默认列表包括旧版使用的 `neox_engine.dll` 和几个候选名，其他名称可自行添加。仅检查已加载的模块。

| 选项 | 默认值 | 作用 |
| --- | --- | --- |
| Enabled | 1 | 缺少配置或未显式启用时不加载模组 |
| Executable | 空 | 可指定游戏 EXE 文件名，避免同目录启动器也执行初始化 |
| EngineModules | 见 INI | 逗号分隔的 DLL 文件名，命中一个即可 |
| Python | auto | 有可用的 Python 待处理调用接口时优先在解释器主线程调度。启动前接口缺失或超时会转入原生工作线程 |
| PythonModule | 空 | 默认检查引擎模块。如果宿主单独加载 Python，则填写该 DLL 名称，例如 python310.dll |
| ReadyModules | 空 | 可选的 Python 模块清单。填入后强制等待所有模块且要求解释器主线程调度 |
| TimeoutMs | 90000 | 引擎和 Python 初始化阶段、模块就绪阶段各自的等待上限 |
| SettleMs | 2000 | 检测到引擎后等待的时间。配置 ReadyModules 时，模块齐全后再等待一次 |
| PendingMs | 3000 | 首次 Python 回调等待上限。已启动的模组保持原线程，场景加载暂停结束后继续更新 |
| TickMs | 33 | 两次调度之间的最小休眠间隔，实际更新时间取决于宿主负载 |

旧项目确认依赖三个 Python 模块时，可在现有 `[NeoX]` 段改为以下设置。其他游戏请按真实依赖填写。

```ini
Python=required
ReadyModules=game_kernel,common_tools.timer,cc
SettleMs=2000
```

选择 `Python=required` 时，缺少 Python、主线程调度接口或所需模块会停止启动并记录原因。只运行线程安全的独立原生模组时，可设置 `Python=off` 并清空 `ReadyModules`。没有使用旧版 Python 脚本、DX11 叠加层、Qt 窗口或任意源码执行服务。

## DLL 模组和宿主接口

- 推荐文件名为 `<id>.xmb.dll`。保留旧版 `<id>.nxmod.dll`。带匹配的 `XMOONB_ABI2` 资源标记的 DLL 可直接加载。无标记的普通 `<id>.dll` 需在 `config/plain-dll.txt` 中按行列出 ID，避免把依赖库当作模组运行。例如 `studio.move.dll` 对应一行 `studio.move`。同一 ID 只保留一份。
- 三种后缀均需 x64 原生 ABI 2、导出 `nxe_query_v2`、声明匹配的 ID。BepInEx 的 .NET/C# 插件需要移植。原生模组与游戏同权限，崩溃或内存错误仍可能影响整个进程。
- 生命周期包括 `onLoad`、`onReady`、`host.started`（值为 `neox`）、`neox.ready`（引擎名）、`onUpdate` 和正常请求停止时的逆序 `onUnload`。更新使用真实经过的秒数，与渲染帧没有固定对应关系。
- 可用 `xmoonb::Game(c).find("neox")` 读取 `engine`（字符串）、`pythonReady`、`pythonThread`（布尔值）和 `threadId`（int64）。这些值反映启动时的状态。原生工作线程不能直接调用限定主线程的游戏 API。解释器主线程与渲染线程也可能不同。角色、场景等对象需要各游戏的公开接口和适配，包内没有通用角色绑定。
- 主程序可通过本地 `version.dll` 的 C 导出调用 `int XMoonB_Status(void)`，返回 0 等待、1 运行、2 停止或跳过、-1 错误。`int XMoonB_PostCommand(const char*)` 接受一条最多 4095 字节的 UTF-8 命令，返回 1 表示入队，返回 0 表示忙或未运行。可提交 `help` 及已安装模组注册的命令，输出写日志。每次只保留一条待执行命令。
- 宿主退出前可调用 `void XMoonB_RequestStop(void)`，继续驱动 Python 主循环直到状态 2，再释放引擎。不要在回调中同步等待退出。强制结束进程、直接终止解释器或无法恢复调度时，无法保证执行卸载回调。框架不会在 DllMain 内调用模组清理代码。

## 诊断

| 现象 | 检查项 |
| --- | --- |
| 没有新日志 | 主程序是否实际加载本地 version.dll，安装位置、Enabled、Executable 和目录写权限是否正确 |
| NeoX engine not found | 核对主程序加载的引擎 DLL 文件名与启动时间。静态链接、只使用系统 DLL 或禁止模组的宿主不适用 |
| Python initialization timeout | 核对 PythonModule。只需独立原生插件时可用 off |
| readiness timeout | 核对 ReadyModules 中的名字和实际初始化条件 |
| skipped 或 ready 数量偏少 | 逐项查看插件状态、架构、导出名、依赖版本、重复 ID 和禁用清单 |

只在允许本地模组的环境下使用。没有尝试绕过反作弊、完整性检查或游戏的加载限制。

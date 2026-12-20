# XMoonB

**面向 NeoX 的原生 DLL 模组框架** · Windows x64 · C/C++ ABI 2 · MIT

[下载 3.0 预览版](https://github.com/KongDie/XMoonB/releases/tag/v3.0.0-preview.1) · [安装与排错](neox/README.md) · [SDK 文档](SDK.md) · [示例模组](samples/neox.hello.cpp)

XMoonB 在引擎就绪后加载模组，按依赖顺序初始化，并在运行期间分发更新、事件和命令。你可以用一份 C++ 源码编写模组，在独立宿主中测试，再把编译好的 DLL 安装到支持它的游戏里。

> **兼容范围**　NeoX 启动包要求 Windows x64 宿主允许本地模组并实际加载同目录的 `version.dll`。预览版已通过模拟引擎和本机 CPython 测试，尚未验证具体游戏版本。只在获准使用模组的环境中加载可信 DLL。

## 下载和安装

从 [GitHub Releases](https://github.com/KongDie/XMoonB/releases) 选择需要的文件。运行预编译的 NeoX 包无需安装 Visual Studio、Python 或 Qt。

| 文件 | 用途 |
| --- | --- |
| [XMoonB-NeoX-win-x64.zip](https://github.com/KongDie/XMoonB/releases/download/v3.0.0-preview.1/XMoonB-NeoX-win-x64.zip) | 运行包，含启动 DLL、配置和六个工具插件 |
| [neox.hello.xmb.dll.zip](https://github.com/KongDie/XMoonB/releases/download/v3.0.0-preview.1/neox.hello.xmb.dll.zip) | 可选示例，通过日志验证加载和更新 |
| [XMoonB-NeoX-source.zip](https://github.com/KongDie/XMoonB/releases/download/v3.0.0-preview.1/XMoonB-NeoX-source.zip) | 完整源码、SDK、模板和测试 |
| [SHA256SUMS.txt](https://github.com/KongDie/XMoonB/releases/download/v3.0.0-preview.1/SHA256SUMS.txt) | 三个压缩包的 SHA-256 校验值 |

1. 关闭游戏，将运行包解压至**游戏主程序所在目录**。如果已有同名 DLL，请先确认其用途并做好备份。不要覆盖 Windows 系统文件。
2. 将示例包解压到 `XMoonB\` 目录，或将可信的 `*.xmb.dll` 放入 `XMoonB\plugin\`。目录结构如下。
3. 启动游戏，打开 `XMoonB\LogOutput.log`。默认六个工具都加载后会显示 `[boot] ready 6/6`。添加示例后应为 `7/7`，并出现 `[neox.hello] first update`。

```text
Game.exe
version.dll
XMoonB/
├── loader.ini
├── plugin/
│   ├── neox.hello.xmb.dll     可选
│   └── tools.*.xmb.dll
├── config/                    首次启动生成
└── LogOutput.log
```

需要停用单个模组时，在 `XMoonB/config/disabled.txt` 中每行填写一个 ID，例如 `neox.hello`，然后重启。将 `loader.ini` 中的 `Enabled` 改为 `0` 可暂停整个框架。卸载时移走本包提供的 `version.dll` 和 `XMoonB` 目录。

## 引擎与模组兼容性

- **引擎检测**　默认检查 `neox_engine.dll` 等候选名。可通过 `EngineModules` 指定名称，用 `Executable` 限定主程序。遇到启动超时，先查看[配置和诊断表](neox/README.md)。
- **线程**　`Python=auto` 优先使用解释器主线程。开始加载模组前，若解释器不可用，可回退到原生工作线程。依赖 Python 主线程时使用 `Python=required`，纯原生独立模组可选 `off`。工作线程不能直接调用限定游戏主线程的接口。
- **插件格式**　支持 `<id>.xmb.dll`、兼容的 `<id>.nxmod.dll` 及在 `config/plain-dll.txt` 中按 ID 登记的 `<id>.dll`。都需要导出 `nxe_query_v2`。BepInEx 的 C# 托管插件需要移植。
- **游戏对象**　默认节点 `neox` 提供引擎名和调度信息。角色、场景与游戏方法需要对应游戏的适配器。框架没有自动显示的游戏内窗口。桌面查看器和 Python 调试控制台由独立示例宿主提供。

## 编写第一个模组

源码构建需要 64 位 Python 3.9+ 和 C++17 编译器。Windows 可将 [w64devkit](https://github.com/skeeto/w64devkit) 的 `bin` 加入 PATH，或使用已安装 Windows SDK 的 x64 MSVC。

在源码根目录运行以下命令，生成模板并打包。

```bat
build.cmd new studio.hello
build.cmd mod mods\studio.hello.cpp
build.cmd pack studio.hello
```

编译结果位于 `out/plugin/studio.hello.xmb.dll`。注册 ID 必须与文件主名一致。下面的示例在所有插件就绪后记录一条日志。

```cpp
#include <xmoonb/mod.hpp>

class Hello final : public xmoonb::Mod {
public:
    void onReady(xmoonb::Context& c) override {
        c.log("Hello from studio.hello");
    }
};

XMOONB_MOD(Hello, "studio.hello", "Hello", "1.0.0", "")
```

[完整示例](samples/neox.hello.cpp) 演示如何订阅 `neox.ready`、处理首次更新和注册命令。依赖版本、对象读写、跨模组服务和卸载顺序见 [SDK.md](SDK.md)。

## 在独立宿主中试用

无需游戏即可在示例场景中测试插件。运行 `build.cmd build`，再启动 `out\XMoonB.exe`。依次输入下列命令，观察标记点的 X 坐标从 3.5 变为 4.5。

```text
inspect scene/marker
invoke scene/marker moveBy 1 0 0
inspect scene/marker
quit
```

| 入口 | 用途 |
| --- | --- |
| `out\XMoonB.exe --check` | 检查并实际加载、卸载示例目录中的插件 |
| `python launcher.py` | 在 Python 实例上使用同一套原生插件 |
| `start.cmd` | 启动可选 PyQt5 桌面，需先执行 `python -m pip install -r requirements-gui.txt` |
| `python3 modkit.py build` | 在 Linux 编译独立宿主和 `.xmb.so` 模组 |

六个工具插件提供对象树、检查器、接口清单、日志、控制台和插件管理。可执行的命令取决于当前宿主及已加载插件，详见[命令速查](XMoonB-AI-Guide.md)。

## 构建与测试 NeoX 启动包

在 Windows 命令提示符中运行。产物位于 `out/dist/`。

```bat
build.cmd neox
build.cmd mod samples\neox.hello.cpp
build.cmd pack neox.hello
build.cmd test
build.cmd neox-test
python -B tests\neox.py --release
```

最后一条命令会在临时目录加载刚生成的两个二进制包。只对可信的本地构建运行。测试覆盖版本接口转发、延迟启动、Python 调度、原生回退、依赖、重复 ID 和正常卸载。

## 许可证

XMoonB 源码和 SDK 采用 [MIT 许可证](LICENSE)。分发副本或重要部分时请保留版权和许可声明。使用 w64devkit 构建的发布包附带 [MinGW-w64 运行库声明](COPYING.MinGW-w64-runtime.txt)。可选桌面依赖 [PyQt5](https://www.riverbankcomputing.com/software/pyqt/) 适用其自身许可，NeoX 运行包不包含 PyQt5。

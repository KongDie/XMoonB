# XMoonB 3.0 模组开发与调试命令

将这份指南和 SDK 一起交给编写 DLL 的助手。先确认宿主提供的对象路径和方法签名，再生成插件。默认以单个 C++17 插件交付。框架可在 C++ 或 Python 宿主中运行，插件无需依赖查看器或 Python 控制台。

## NeoX 与独立示例

使用 `build.cmd neox` 构建的 Windows x64 启动包时，插件装在游戏主程序旁的 `XMoonB/plugin`，日志见 `XMoonB/LogOutput.log`。可用 `samples/neox.hello.cpp` 验证初始化和更新。默认只注册了 `neox` 元数据节点，场景路径需游戏适配器提供。原生模式下回调使用独立工作线程。需要 Python 主线程的模组使用 `Python=required`。运行包没有游戏内终端，以下示例命令可在独立示例宿主中操作。

## 先采集真实接口

在已经接入 XMoonB 的宿主中运行下面的命令。`scene/marker` 是自带示例，实际开发时换成目标对象路径。终端中的 `help` 只列已加载的命令。

```text
help
plugins
gameapi
objects
children scene
search marker
gameapi scene/marker
inspect scene/marker
```

`gameapi` 只列出接口。`inspect` 会读取公开属性。对象层级只包含注册的实例，不把属性、坐标或容器当作物体。存在重名时使用完整路径。`#2` 这样的 ID 只在当前对象存活时有效。

## 框架命令速查

| 目的 | 命令示例 | 所需插件 |
| --- | --- | --- |
| 获取根对象和成员签名 | `gameapi`、`gameapi scene/marker` | tools.schema |
| 列出所有物体或直接子对象 | `objects`、`children scene` | tools.explorer |
| 查找、选中和刷新 | `search Marker`、`select scene/marker`、`tree.refresh` | tools.explorer |
| 查看、前进、后退 | `inspect #2`、`forward`、`back`、`inspector.refresh` | tools.inspector |
| 写入字符串 | `edit scene/marker label "Spawn A"` | tools.inspector |
| 写入三维坐标 | `edit scene/marker position 1 2 3` | tools.inspector |
| 调用方法 | `invoke scene/marker moveBy 1 0 0` | tools.inspector |
| 查看、筛选和清空日志 | `logs`、`logs tools.inspector`、`logs.clear` | tools.log |
| 插件列表、刷新和更改下次启动状态 | `plugins`、`plugins.refresh`、`plugins.toggle tools.explorer` | tools.plugins |
| 控制台历史和清空输出 | `history`、`console.clear` | tools.console |
| 读取当前节点或指定路径 | `py sel.get("position")`、`py objects.find("scene/marker").path` | tools.console 和 Python 宿主的 `--python` |
| 列命令、退出终端 | `help`、`quit` | 宿主 |

`plugins.toggle` 只在 Python 启动器中写入禁用文件，重启后生效。日志筛选条件持续到下一次运行 `logs`。Python 编辑器中直接输入源码，不加 `py`。编辑器按 Ctrl+Enter 提交。`sel` 为当前选择的节点，未选择或失效时为 `None`。执行 Python 是可选的高权限调试功能，普通 DLL 模组无需启用。

## 生成 DLL

在 Windows x64 SDK 根目录的命令提示符中选择一个模板，避免用同一个 ID 重复生成。

```bat
build.cmd new studio.move --game
build.cmd mod mods\studio.move.cpp
build.cmd pack studio.move
```

- 普通命令或事件插件用 `build.cmd new studio.hello`。自定义桌面面板用 `build.cmd new studio.marker --panel`。
- Linux 将 `build.cmd` 换成 `python3 modkit.py`，产物为 `.xmb.so`。
- 文件名、`XMOONB_MOD` 中的 ID 和包名必须一致。入口宏自动提供兼容 ABI 2 的导出。编译无需引入框架私有实现。
- 使用 `<xmoonb/game.hpp>`。通过 `xmoonb::Game game(c)` 构造访问器，调用 `game.find(path)`、`node.get<T>`、`node.set`、`node.call<T>`。字段类型必须与 `gameapi` 输出一致。只读字段不可修改。场景切换后重新查找对象。
- 模组在宿主主线程执行。从 `onLoad` 注册，收到 `onCommand` 或 `onEvent` 后再操作。回调异常要处理，避免插件被停用。依赖项写入注册宏最后一个参数。不要依赖用户打开任何面板或事先选中对象。

## 验收和交付

1. 将编译结果放入测试宿主的 `plugin` 目录，重启并运行 `--check`。检查同一个 ID 是否残留两种后缀。只运行来源可信的二进制。
2. 在独立示例中，先运行 `inspect scene/marker`，再运行 `studio.move scene/marker`，最后再次检查。预期 X 增加 1，`moves` 增加 1。重复测试场景不存在、只读成员、异常参数和对象失效。
3. 关闭查看器后验证模组。示例命令为 `out\XMoonB.exe --disable tools.explorer --disable tools.inspector`。不要把查看器的注册命令作为普通模组的依赖。
4. 交付模组源码、目标架构、依赖版本、构建命令和实际验证结果。Windows 的 `out/dist/<id>.xmb.dll.zip` 仅包含 `plugin/<id>.xmb.dll` 和适用的许可声明。未实际完成的平台测试需明确标注。

# XMoonB 3.0 模组开发与调试命令

将这份指南和 SDK 一起交给编写 DLL 的助手。先确认宿主提供的对象路径和方法签名，再生成插件。默认以单个 C++17 插件交付。框架可在 C++ 或 Python 宿主中运行，插件无需依赖查看器或 Python 控制台。

## NeoX 与独立示例

使用 `build.cmd neox` 构建的 Windows x64 启动包时，插件装在游戏主程序旁的 `XMoonB/plugin`，日志见 `XMoonB/LogOutput.log`。可用 `samples/neox.hello.cpp` 验证初始化和更新。默认只注册了 `neox` 元数据节点，场景路径需游戏适配器提供。原生模式下回调使用独立工作线程。需要 Python 主线程的模组使用 `Python=required`。框架默认不安装工具。通过宿主文档和 `xmoonb::Game` 获取公开接口。

## 确认真实接口

先从宿主获取对象路径，再通过 `game.roots()`、`obj.children()`、`obj.members()` 确认字段类型、读写权限和方法签名。独立终端中的 `help` 仅列出当前宿主和已安装模组注册的命令。`scene/marker` 属于示例宿主，不代表真实游戏路径。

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
- 使用 `<xmoonb/game.hpp>`。通过 `xmoonb::Game game(c)` 构造访问器，调用 `game.find(path)`、`node.get<T>`、`node.set`、`node.call<T>`。字段类型必须与宿主声明一致。只读字段不可修改。场景切换后重新查找对象。
- 模组回调固定在宿主选择的线程执行。从 `onLoad` 注册，收到 `onCommand` 或 `onEvent` 后再操作。回调异常要处理，避免插件被停用。依赖项写入注册宏最后一个参数。不要依赖用户打开任何面板或事先选中对象。

## 验收和交付

1. 将编译结果放入测试宿主的 `plugin` 目录，重启并运行 `--check`。检查同一个 ID 是否残留两种后缀。只运行来源可信的二进制。
2. 在独立示例中运行两次 `studio.move scene/marker`，预期 X 每次增加 1。重复测试场景不存在、只读成员、异常参数和对象失效。
3. 只保留自己开发的模组及明确声明的依赖，确认可以独立运行。
4. 交付模组源码、目标架构、依赖版本、构建命令和实际验证结果。Windows 的 `out/dist/<id>.xmb.dll.zip` 仅包含 `plugin/<id>.xmb.dll` 和适用的许可声明。未实际完成的平台测试需明确标注。

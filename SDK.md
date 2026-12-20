# XMoonB 3.0 Preview 开发接口

## 使用独立 SDK

独立 SDK 包含 `sdk/`、`template/`、`samples/`、构建脚本、示例 API 和开发文档。它不包含运行库或启动器。普通模组和可选工具都通过同一套接口接入。Windows 使用 x64 w64devkit 或 MSVC 加 Windows SDK，另需 Python 3.9+。在 SDK 根目录执行。

```bat
build.cmd new studio.move --game
build.cmd mod mods\studio.move.cpp
build.cmd pack studio.move
```

生成 `out/plugin/studio.move.xmb.dll`。压缩包 `out/dist/studio.move.xmb.dll.zip` 只打包指定的插件和适用的许可声明。使用 MinGW-w64 发布二进制时，请在 SDK 根目录保留 `COPYING.MinGW-w64-runtime.txt`。Linux 使用 `python3 modkit.py` 替代 `build.cmd`。构建产物须与宿主的平台和架构匹配。

## 加载与生命周期

一个库对应一个 ID。建议用 `作者.插件名` 的小写英文形式，首字符须为 a 到 z，后续允许小写字母、数字、点、下划线和连字符，最多 64 字符。源码名、DLL 主文件名和注册 ID 保持一致。每个模块只能使用一次 `XMOONB_MOD`。版本为三段数字，依赖形如 `studio.api@1.0.0,other.lib@2.1.0`，版本号表示最低要求。

1. 宿主在主线程构建对象服务并调用 `start`。框架只扫描指定根目录下的 `plugin` 直属文件，最多 256 个候选库。先排除重复 ID 和禁用项，再读取模块描述并按依赖排序。
2. 在 `onLoad` 中注册命令、订阅事件、提供服务、读取配置并声明界面。所有可用模块加载后进入 `onReady`。需要依赖的服务应显式声明提供方的 ID 和版本。
3. 通过 `onUpdate`、`onEvent`、`onCommand` 处理运行时逻辑。`Context::setting` 和 `save` 对应 `config/mod.<id>.ini`。应用自定义动作可用 `Context::before<T>` 修改或取消。动作须由宿主先声明。
4. 场景销毁前撤销绑定，换场景后重新查找对象。`onUnload` 逆依赖顺序执行，应解除面板并释放资源。不要在线程间保存裸回调指针或在回调中递归调用宿主入口。C++ 异常会由模板边界捕获。原生访问冲突仍可能让整个进程退出。

## NeoX 启动包

`build.cmd neox` 使用同一运行库源码生成自包含的 `version.dll`。模组仍通过 `XMOONB_MOD` 注册，参见 `samples/neox.hello.cpp`。只有已绑定的对象可用。内置 `neox` 节点公开引擎名、Python 就绪状态、是否在解释器线程执行和回调线程 ID。所有回调保持在同一线程上。原生回退模式使用独立线程，只能执行线程安全的操作。需要解释器主线程时设置 `Python=required`。场景示例中的路径不会自动出现在游戏内。

Windows 版从 Preview 2 起支持自声明的单 DLL 模组。用资源编译器将 `XMOONB_ABI2 RCDATA { "studio.move" }` 编入 `Studio.Move.dll`。资源是小写 ASCII ID 原始字节，末尾不加 NUL。文件主名按 ASCII 小写匹配，描述符 ID 必须完全一致。加载器先按数据映像读取资源，禁用和重名检查通过后才正常载入 DLL。亦可通过 `config/plain-dll.txt` 逐行指定普通 DLL 的 ID。既没有资源标记又未登记的普通 DLL 不会作为模组执行。三种文件名共享 ABI、禁用列表和重复检查。详细配置及 C 导出请见 [NeoX 使用说明](neox/README.md)。

## 模组操作对象

下面的代码可放在 `onCommand` 中，参数 `c` 是 `xmoonb::Context&`。完整模板见 `template/live.cpp`。

```cpp
#include <xmoonb/game.hpp>

void move_marker(xmoonb::Context& c) {
    try {
        xmoonb::Game game(c);
        auto marker = game.find("scene/marker");
        auto position = marker.get<xmoonb::Vec3>("position");
        marker.set("label", std::string("Waypoint"));
        auto next = marker.call<xmoonb::Vec3>("moveBy", xmoonb::Vec3{1,0,0});
        c.log(std::to_string(position.x) + " -> " + std::to_string(next.x));
    } catch (const std::exception& e) {
        c.log(e.what());
    }
}
```

`roots()`、`byType()`、`find()`、`tryFind()` 和 `fromId()` 用来寻找对象。对象支持 `info()`、`alive()`、`parent()`、`children()` 和 `members()`。检查对象或调用方法不依赖用户选中任何节点。路径属于当前宿主。示例路径无法代替其他宿主的接口清单。

| Game API | C++ | Python 绑定 | 备注 |
| --- | --- | --- | --- |
| `bool` | `bool` | `BOOL` | 布尔值 |
| `int64` | `int64_t` | `INT` | 有符号整数 |
| `double` | `double` | `NUMBER` | 有限数 |
| `string` | `std::string` | `TEXT` | UTF-8 最多 255 字节 |
| `Vec3` | `xmoonb::Vec3` | `VEC3` | 三个有限数 |
| `void` | `void` | `VOID` | 仅作为方法返回值 |

一次方法调用最多 8 个参数。签名在调用前验证。对象路径最多 255 字节，类型名和成员名最多 63 字节。数组和字典没有通用跨 DLL 类型，按数据模型提供长度、按索引读取等方法，或在宿主中声明专用服务。框架不会把容器和坐标作为子物件自动展开。

## 原生宿主

使用 `build.cmd runtime` 构建运行库。C++17 工程添加 `sdk` 到头文件路径并链接 `out/XMoonB.Runtime.lib`，将 `XMoonB.Runtime.dll` 和 `plugin` 放到宿主选择的运行目录。以下函数在拥有主循环的项目中可拆为启动、逐帧和退出三段。

```cpp
#include <xmoonb/host.hpp>

void one_frame(const std::filesystem::path& root) {
    int64_t level = 1;
    xmoonb::Host app(root);
    auto obj = app.objects().add("box", "Block");
    obj.property<int64_t>("level", [&]{ return level; }, [&](int64_t v){
        if (v < 1 || v > 100) return false;
        level = v;
        return true;
    });
    app.start();
    app.tick(1.0 / 60.0);
    app.stop();
}
```

让对象与其回调的生命周期覆盖 `stop()`。单个物体销毁前调用 `app.objects().remove(id)`，重建整个场景时先 `reset()`，注册新节点，再调用 `app.publish("game.scene", name)`。原生应用不依赖解释器。若使用 C 接口，参见 `sdk/xmoonb/host.h`、`game_host.h`。两套注册方式任选一种，避免在同一宿主中注册两次同名服务。

## Python 宿主

把完整工程的 `bindings` 加入 Python 导入路径。下面从完整工程根目录运行，用示例对象演示一次共享读写。

```python
import sys
sys.path.insert(0, 'bindings')
from xmoonb import Application
from example.shared import attach

with Application('out') as app:
    marker, node = attach(app.objects)
    app.start()
    app.execute('edit scene/marker position 1 2 3')
    app.tick(1 / 60)
    print(marker.position)
```

公开现有实例时用 `app.objects.expose(name, instance, parent)`。在 `@property` 下标注 `@public_field(VEC3)`，提供 setter 才允许写入。用 `@public_method(返回类型, 参数类型...)` 声明可调用方法。无法修改类时用 `objects.add` 建立节点，在节点上显式注册 `field` 或 `method`。场景切换时用 `app.objects.reset()`，重建后调用 `app.scene_changed(name)`。Python 版本的服务和原生版本使用同一接口，分别作用于当前进程中的实例。

## 自定义 DLL 面板

`build.cmd new studio.marker --panel` 生成完整示例。包含 `<xmoonb/desktop.hpp>` 后，持有一个 `xmoonb::Panel`，在 `onLoad` 中使用 `panel.mount(c, "studio.marker", "form", "Marker")` 注册。后续使用下面的记录绘制自定义界面。

```cpp
panel.post("begin");
panel.post("text", "Marker tools");
panel.post("value", "Position X", "3.5");
panel.post("button", "Move +1", "studio.marker move");
panel.post("end");
```

使用 `c.command` 注册按钮对应的命令。用户点击按钮时才把命令发回运行库。在 `onUnload` 中调用 `panel.unmount()`。面板只发送 UTF-8 文本，桌面宿主拷贝数据并在回调返回后渲染。当前通用面板支持文本、键值和按钮。无桌面时请保留可用的命令入口。

## 从 NXE 2.2 迁移

新代码优先使用 `xmoonb` 命名空间、`XMOONB_MOD` 和 `.xmb.dll`。为保持 ABI 2，底层保留 `nxe_query_v2`、`nx_host_v2_*`、`nxe.game` 和旧头文件。加载器也识别 `.nxmod.dll`。同 ID 的多个文件会全部跳过，保留一个即可。旧版代理、Python 单文件插件和 BepInEx 托管插件不能直接作为本版 DLL 使用。

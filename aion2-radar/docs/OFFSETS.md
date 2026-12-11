# 偏移获取指南（游戏每次大版本更新后做一次）

AION2-Radar 不硬编码任何地址。所有版本相关偏移都放在 `offsets.json`，更新游戏后只需重跑 Dumper-7 填表。

## 1. 用 Dumper-7 还原符号

```bash
git clone https://github.com/Encryqed/Dumper-7
# 打开 Dumper-7.sln（VS2022），Release|x64 编译
Dumper-7.exe --path "C:\NC\Purple\Aion2\Binaries\Win64" --out dump_out
# 或直接拖 Aion2.exe 到 Dumper-7.exe
```

产出（在 `dump_out/`）：
- `GWorld.txt` —— 全局变量地址表 → 找 `GWorld` `GEngine` `GNames` `GObjects`
- `NamePool.cpp` —— FNamePool 布局参数（block 大小/偏移）
- `SDK/` —— 完整类结构 → 用下面的搜索确认结构体偏移

## 2. 需要抄进 offsets.json 的字段

在 `dump_out/SDK/` 里 grep：

| offsets.json 键 | Dumper-7 里找 |
|---|---|
| `ue5.GWorld` | `GWorld.txt` 的 `GWorld` 行（对模块基址的 RVA） |
| `ue5.GNames` | 同上 `GNames` 行 |
| `structs.UWorld.PersistentLevel` | `SDK/Engine_classes.hpp` → `class UWorld` 的 `PersistentLevel` Offset 注释 |
| `structs.UGameInstance.LocalPlayers` | `SDK/Engine_classes.hpp` → `class UGameInstance` |
| `structs.ULocalPlayer.PlayerController` | `SDK/Engine_classes.hpp` → `class ULocalPlayer` |
| `structs.APlayerController.Pawn` | `SDK/Engine_classes.hpp` → `class APlayerController` 的 `Pawn`/`AcknowledgedPawn` |
| `structs.ULevel.Actors` | `SDK/Engine_classes.hpp` → `class ULevel` 的 `Actors`（TArray） |
| `structs.AActor.RootComponent` | `class AActor` 的 `RootComponent` |
| `structs.AActor.NamePrivate` | `class AActor` 的 `NamePrivate`（FName） |
| `structs.USceneComponent.ComponentToWorld` | `class USceneComponent` 的 `ComponentToWorld`（FTransform） |

## 3. 实体类名适配

雷达用 **FName 关键词匹配** 而不是 UClass 比较——这样不用抄类指针，只要把 `entities.classes` 里的关键词改成当前版本的实体命名习惯即可。方法：

1. 先用 `entities.classes` 全空跑一次（改 offsets.json 加 `"debug_dump_all": true` 的方式临时打印前 200 个 actor 的 FName）
2. 从打印里归纳：敌对玩家类叫什么（AION2 里通常是 `PlayerCharacter`/`Daeva` 前缀）、怪物、采集物（`Ore/Herb/Aether`）、传送门
3. 填回 `offsets.json`

## 4. 无偏移兜底

`ue5.GWorld` 填 `0` 时程序会自动扫描 `.text` 段所有 `mov rax,[rip+X]` 引用并验证 `UWorld->PersistentLevel->Actors` 链可读，命中即用。`GNames` 没有兜底（必须填）。

## 5. 验证

```bash
# 编译
cmake -B build -G "Visual Studio 17 2022" -A x64 && cmake --build build --config Release
# 运行（游戏需已启动进世界）
build\Release\radar.exe
```

预期：窗口出现，30fps 刷新，状态栏显示 `shown N`（N>0 且移动角色时点位跟随移动即偏移正确）。若 `shown 0` 且 diag 有 `PersistentLevel unreadable` → structs 偏移错；若名字全是空串 → GNames 错。

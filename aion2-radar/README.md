# AION2-Radar

[![Telegram](https://img.shields.io/badge/Telegram-%E4%BA%A4%E6%B5%81%E7%BE%A4-26A5E4?style=flat-square&logo=telegram&logoColor=white)](https://t.me/jiaoliuqunsbl)

AION 2（NCSOFT · UE5）**外部只读雷达**。全程仅 `ReadProcessMemory`，零写入、零注入、零 DLL 加载、零输入模拟——检测面压缩到只剩"打开进程句柄"这一个动作。

> 定位：Aion1 时代"山河辅助"绘制雷达的 AION2 替代物。AION2 的 PvP/雷达赛道几乎空白，这类纯信息展示工具正是补位者。用法与更新见 [交流群](https://t.me/jiaoliuqunsbl)。

## 功能

| 功能 | 说明 |
|---|---|
| 实体雷达 | 敌对玩家（红）、友方（蓝）、怪物（橙）、NPC、采集点（绿）、传送门（紫）、掉落（黄） |
| 距离标注 | 每个点带类型 + 名字 + 米数（UE 单位 cm→m 换算） |
| 滚轮缩放 | 10m ~ 1000m 无级，默认 120m |
| 敌对优先排序 | 敌对玩家置顶渲染 |
| 无偏移兜底 | GWorld 未配置时自动扫描 `.text` 段 `mov rax,[rip+X]` 引用并验证链路 |
| 悬浮窗 | always-on-top 工具窗，不占任务栏 |
| 版本热适配 | 所有偏移在 `offsets.json`，游戏更新后重跑 Dumper-7 填表即可，无需重编译 |

## 技术路线（对应调研报告路线 B）

```
Toolhelp32 定位 Aion2.exe → OpenProcess(VM_READ)          ← 全项目唯一系统交互
  → [GWorld] → UWorld → PersistentLevel → Actors[]        ← 指针链只读遍历
  → AActor.NamePrivate(FName) → FNamePool 还原字符串       ← 实体分类依据
  → RootComponent → ComponentToWorld(FTransform) → 坐标    ← 距离/朝向计算
  → GDI 双缓冲绘制独立窗口
```

**不做什么**：不改游戏内存、不模拟输入、不发包、不加载目标进程模块。纯信息展示。

## 编译

依赖：Windows 10/11、CMake ≥3.16、VS2022（或 x86_64-w64-mingw32-gcc-posix 交叉编译）。

```bash
cmake -B build -G "Visual Studio 17 2022" -A x64
cmake --build build --config Release
# MinGW 交叉（Linux/macOS 上）：
# x86_64-w64-mingw32-cmake -B build -DCMAKE_BUILD_TYPE=Release && cmake --build build
```

产物：`build/Release/radar.exe`（单文件，静态 CRT，无运行库依赖）。

## 使用

1. 启动游戏进入世界（PURPLE/Steam 版均可）
2. `radar.exe`（同目录放 `offsets.json`；首次需管理员权限——`OpenProcess` 跨完整性级别需要）
3. 窗口悬浮于游戏上方，滚轮缩放

偏移获取：游戏版本更新后按 [docs/OFFSETS.md](docs/OFFSETS.md) 重跑 Dumper-7。

## 结构

```
src/main.cpp      入口：进程等待 → 世界初始化 → 窗口 + 工作线程
src/config.cpp    offsets.json 解析（含单头 json.hpp）
src/process.cpp   Toolhelp32 进程/模块定位 + 只读句柄 RAII
src/memory.cpp    RPM 封装 / 指针链 / FTransform / FName
src/ue5.cpp       GWorld 特征扫描 + Actors 遍历 + 实体分类
src/names.cpp     FNamePool（UE4.23+/UE5）条目解析
src/radar.cpp     GDI 双缓冲雷达窗口
offsets.json      全部版本相关数据
```

## 风险与合规

- 本工具对客户端/服务端**零修改**，服务端不可见其存在（不发任何异常数据包）。
- 客户端侧唯一暴露点：`OpenProcess` 句柄。若反作弊（NCGuard）枚举进程句柄表，纯外部只读工具是所有方案中检测面最小的，但**不等于零风险**。
- 运维侧风险为零（无行为输入，不产生任何服务器日志差异）。
- 仅供学习研究 UE5 引擎结构与图形化数据展示；使用造成的账号损失风险自负。

## 交流群

**Telegram 交流群：[https://t.me/jiaoliuqunsbl](https://t.me/jiaoliuqunsbl)** —— 问题反馈、偏移更新、参数调优讨论都在群里。

## License

MIT（见 [LICENSE](LICENSE)）。

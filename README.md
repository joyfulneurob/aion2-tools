# aion2-tools

> 《永恒之塔 2》（AION 2 / NCSOFT · UE5）三个**纯外部**辅助工具的合集：拟人化挂机、本地画质与外观调优、只读实体雷达。
>
> 全部 MIT 开源，免费、无卡密、无后门、无遥测。

[![AION 2](https://img.shields.io/badge/game-AION%202%20%28UE5%29-8B5CF6?style=flat-square)](#)
[![license](https://img.shields.io/badge/license-MIT-blue?style=flat-square)](#license)
[![python](https://img.shields.io/badge/python-3.9%2B-3776AB?style=flat-square&logo=python&logoColor=white)]()
[![c++](https://img.shields.io/badge/C%2B%2B-17-00599C?style=flat-square&logo=cplusplus&logoColor=white)]()
[![Telegram](https://img.shields.io/badge/Telegram-%E4%BA%A4%E6%B5%81%E7%BE%A4-26A5E4?style=flat-square&logo=telegram&logoColor=white)](https://t.me/jiaoliuqunsbl)

**交流群：[https://t.me/jiaoliuqunsbl](https://t.me/jiaoliuqunsbl)** —— 问题反馈、偏移更新、用法讨论都在群里。

---

## 三个项目

| 项目 | 语言 | 一句话 | 对外行为 |
|---|---|---|---|
| **[Aion2-HumanBot](aion2-humanbot/)** | Python | 拟人化挂机框架：把人因模型（反应延迟/输入抖动/贝塞尔轨迹/走神/疲劳/作息班次）塞进输入序列 | 截屏 + `SendInput` 输入模拟，**零注入、零内存读写** |
| **[Aion2-LocalTweak](aion2-localtweak/)** | Python | 本地画质预设 + 外观 mod 管理 + pak 只读解析，带台账可一键回滚 | **纯本地文件层**，不开游戏进程、零网络、零注入 |
| **[AION2-Radar](aion2-radar/)** | C++17 | 外部只读实体雷达：玩家/怪物/NPC/采集点/传送门/掉落分类绘制 | 仅 `OpenProcess` + `ReadProcessMemory`，**零写入、零注入、零 DLL** |

三者可以独立使用，也可以组合：雷达看局势、HumanBot 挂机、LocalTweak 调画质和皮肤。

## 仓库结构

```
aion2-tools/
├─ aion2-humanbot/          # 拟人化挂机框架（Python）
│  ├─ main.py               # 总装：调度 → 视觉 → 战斗 → 恢复
│  ├─ humanbot/             # 人因模型 / 输入后端 / 视觉 / 战斗 / 作息
│  ├─ rotations/            # 职业循环（键位 + 谓词 + 冷却）
│  ├─ config.json           # 全部行为参数
│  └─ selftest.py           # 离线自测（20 项，不碰游戏）
├─ aion2-localtweak/        # 本地画质 / 外观调优（Python）
│  ├─ paktool/              # ini 预设 / pak 只读解析 / 外观包安装
│  ├─ packs/                # 外观包示例
│  └─ selftest.py           # 合成数据自测（32 项）
└─ aion2-radar/             # 外部只读雷达（C++17 / CMake）
   ├─ src/                  # 进程 / 内存 / UE5 遍历 / GDI 绘制
   ├─ offsets.json          # 全部版本相关偏移
   └─ docs/OFFSETS.md       # 偏移获取流程（Dumper-7）
```

## 快速开始

```bash
git clone https://github.com/joyfulneurob/aion2-tools.git
```

**Aion2-HumanBot**

```bash
cd aion2-humanbot
pip install -r requirements.txt
python selftest.py          # 先跑离线自测，ALL PASS 再继续
python main.py --dry-run    # 干跑：只截屏 + 判定，不发送任何输入
python main.py              # 正式挂机（F12 panic 立即冻结）
```

**Aion2-LocalTweak**

```bash
cd aion2-localtweak
python selftest.py                          # 32 项 ALL PASS
python -m paktool.ini apply performance     # 性能档；quality / afk 另两档
python -m paktool.ini restore               # 回滚
```

**AION2-Radar**

```bash
cd aion2-radar
cmake -B build -G "Visual Studio 17 2022" -A x64
cmake --build build --config Release
# 产物 build/Release/radar.exe，同目录放 offsets.json，首次运行给管理员权限
```

## 设计边界（三个项目共同的取舍）

- **不注入、不写内存、不加载 DLL、不 Hook 游戏**：三个项目都没有"客户端检测面"，检测面只剩系统调用本身（句柄 / 截屏 / 输入）。
- **能不开的就不开**：雷达只读，HumanBot 的 `--dry-run` 只截屏，LocalTweak 完全不碰进程。
- **偏移与参数全部外置**：游戏更新后改 JSON / ini 即可，不用重编译（雷达也可只换 `offsets.json`）。
- **台账可回滚**：LocalTweak 每次落地前备份并记录 sha1，一条命令全撤。

## 免责声明

> 本项目仅供**客户端完整性研究、UE5 结构与图形化数据展示**等学习研究用途。三个工具都会**违反《永恒之塔 2》服务条款**，使用即存在封号风险——人因模型与只读设计只是降低识别概率，**不等于零风险**。禁止用于商业代练、工作室、破坏游戏经济等场景。因使用本项目造成的账号、财产损失由使用者自行承担。

## 交流与贡献

- Telegram 交流群：[https://t.me/jiaoliuqunsbl](https://t.me/jiaoliuqunsbl)
- Issue / PR 欢迎：偏移失效、新的职业循环、新的外观包格式都欢迎提。
- 提 PR 请保持"纯外部"边界：不引入注入、不改游戏内存、不写回 pak。

## License

MIT，见各子目录 `LICENSE`。免费，无卡密，无后门；欢迎 fork 改人因参数、加职业循环、补偏移。

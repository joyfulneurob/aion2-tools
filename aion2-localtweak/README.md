# Aion2-LocalTweak

[![Telegram](https://img.shields.io/badge/Telegram-%E4%BA%A4%E6%B5%81%E7%BE%A4-26A5E4?style=flat-square&logo=telegram&logoColor=white)](https://t.me/jiaoliuqunsbl)

> 永恒之塔2（AION 2）本地画质/外观调优工具 —— 纯本地文件层，零网络行为、零进程行为，不接触游戏进程。

**这是给 UE5 玩家与 mod 作者的免费开源工具（MIT）。**

## 一、定位

AION 2 全程在线 + NCGuard，但**本地文件替换（mod）与 ini 画质调整在可查证范围内无封禁记录**（社区 mod 站常态化分发外观替换包；竞品官网甚至不涉足此领域）。本项目把三件事做成一个带台账、可一键回滚的工具：

1. **画质预设**：性能/画质/挂机三档（关 VSync、关帧生成器、限帧）——对应玩家实证「画面设置影响攻速手感」
2. **外观替换**：本地皮肤/翅膀/武器 mod 管理（loose 文件层）
3. **pak 检查**：只读解析游戏资源包，导出目标文件供 FModel 编辑

## 二、原理：UE 挂载优先级

```
loose file（Content/ 下同名文件）  >  .pak  >  .utoc/.ucas (Zen)
```

因此「修改」= 把替换文件放到 `Content` 同名路径；「卸载」= 删掉该文件。**原始 pak 永不写回**，游戏目录零破坏。所有落地动作记进 `LocalTweak-manifest.json` 台账，`rollback` 一键全撤。

## 三、用法

```bash
# 三档画质（自动备份 GameUserSettings.ini → .LocalTweak.bak）
python -m paktool.ini apply performance   # 或 quality / afk
python -m paktool.ini restore             # 回滚到最原始备份

# pak 检查与导出（只读）
python -m paktool.pak inspect "C:/Games/AION2/Content/Paks/xxx.pak"
python -m paktool.pak extract xxx.pak Daeva out/   # 按名字子串导出

# 外观包
python -m paktool.cosmetic install packs/my-skin/  # 装到 loose 层
python -m paktool.cosmetic uninstall /Game/Characters/Daeva/
python -m paktool.pak rollback <游戏根目录>        # 一键全撤

# 自测（合成数据，不碰游戏文件）
python selftest.py     # 32 项 ALL PASS
```

## 四、安全边界

- **只处理明文 pak**：遇到 AES 加密索引直接报错退出（提取 key 需运行时注入，超出本工具定位，不做）
- **加密 ini 不碰**：只改已知键，未知键原样保留
- **零进程交互**：不开游戏进程、不注入、不 hook——NCGuard 无检测面
- **台账 + 备份**：每次改动先备份再落地，manifest 记录 sha1 与时间戳

## 五、外观包格式

```
packs/my-skin/
  profile.json    { "name": "...", "entries": { "/Game/.../Body.uasset": "Body.uasset" } }
  Body.uasset     （FModel 导出 → 编辑 → 放这里）
```

## 六、风险边界

- 外观 mod 在多数在线游戏的灰色地带，官方态度从「无视」到「没收物品」不等；改**战斗数值类资源**（伤害/攻速/判定）大概率按作弊处理——本工具定位只做外观与画质。
- pak 解析覆盖 UE4.0–UE5 Zen 的探测，但新版结构变化需要更新 `pak.py`。

## 交流群

**Telegram 交流群：[https://t.me/jiaoliuqunsbl](https://t.me/jiaoliuqunsbl)** —— 问题反馈、偏移更新、参数调优讨论都在群里。

## 七、License

MIT。免费开源，无卡密无遥测（本工具零网络请求）。

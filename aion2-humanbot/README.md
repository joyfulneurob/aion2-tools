# Aion2-HumanBot

[![Telegram](https://img.shields.io/badge/Telegram-%E4%BA%A4%E6%B5%81%E7%BE%A4-26A5E4?style=flat-square&logo=telegram&logoColor=white)](https://t.me/jiaoliuqunsbl)

> 永恒之塔2（AION 2）拟人化挂机框架 —— 行为画像级防封设计，纯外部（视觉 + 输入模拟），零注入零内存读写。

**这是给客户端完整性研究者与挂机脚本作者的免费开源参考实现（MIT）。**

## 一、定位

2025 年 AION 2 的封禁主力不是客户端查杀（NCGuard），而是**服务器侧行为画像 + 经济风控**：12 个月封了 72.7 万账号、韩服对工作室刑事起诉。纯外部工具虽然不会被客户端检测，但「机器人行为特征」会被服务器统计模型识别——24 小时不停手、输入间隔方差为零、从不走神、无作息规律。

本项目的核心价值：把「输入序列」变成「人类行为序列」。参考竞品 aion.onl 的实测要求（切 Aion1 操作模式、F10 菜单）同样佐证——市场主流方案就是纯外部模拟，比拼的是拟人度。

| 维度 | 本项目 | 竞品（发卡制） |
|---|---|---|
| 价格 | 免费开源 | ¥100~¥1600/月（五档代理） |
| 形态 | Python 仓库，可审计可自改 | 黑盒二进制 |
| 防封思路 | 人因模型（可调参数公开） | 未知 |

## 二、架构

```
main.py                 总装：调度 → 视觉 → 战斗 → 恢复
selftest.py             离线自测（20 项，不碰游戏）
config.json             全部行为参数（人因/作息/战斗/恢复）
rotations/gladiator.json 职业循环（键位 + 谓词 + 冷却）
humanbot/
  human.py              人因模型：高斯节奏/贝塞尔轨迹/走神/疲劳
  input.py              输入后端：Win32 SendInput 直调（ctypes）+ pyautogui 兜底
  vision.py             mss 截屏 + OpenCV 血条/目标/CAPTCHA 判定
  scheduler.py          作息调度：班次/休息/每日上限/anti_pattern
  combat.py             战斗循环（按 rotation 优先级出招）
  captcha.py            守护者验证响应（默认暂停+告警）
  hooks.py              断线/死亡等事件钩子（不写死账号密码）
  logging_util.py       日志 + 异常截图
```

## 三、人因模型（防封核心）

每项都可在 config.json `human` 段调：

1. **反应延迟**：每个动作前 80–600ms 高斯延迟（μ=220ms σ=90ms）
2. **输入间隔**：键间隔 50–500ms 高斯（μ=140 σ=60）——服务器统计的就是这个方差
3. **按住抖动**：长按技能键时长 ±（4%–28%）抖动
4. **鼠标轨迹**：三次贝塞尔曲线 + 35% 概率过冲 18px 再回拉（真人手抖特征）
5. **微停顿**：每个动作 6% 概率停 0.4–6 秒（走神/看手机）
6. **走神**：每分钟 8% 概率离开 8–90 秒
7. **疲劳**：连续运行越久，反应延迟均值越慢（会话第 4 小时 ≈ 首小时的 1.4 倍）
8. **作息班次**：`19:30-23:50（工作日）+ 周末双班`，班次起点 ±20 分钟随机漂移，55 分钟休息 5–20 分钟，每日 6 小时上限

## 四、运行

```bash
pip install -r requirements.txt   # mss/opencv/numpy；Windows 输入后端零依赖
python selftest.py                # 先跑离线自测：ALL PASS 才继续
python main.py --dry-run          # 干跑：只截屏+判定，不发任何输入
python main.py                    # 正式挂机（F12 panic 立即冻结）
```

`--dry-run` 观察 vision 判定是否正确（日志打印 hp/target/captcha 状态），确认后再放开输入。

## 五、依赖降级矩阵

| 组件 | 缺失时行为 |
|---|---|
| mss | 退回 PIL.ImageGrab（慢） |
| opencv/numpy | 血条判定退回像素采样（需 config 里手动校准坐标） |
| pyautogui | Windows 无影响（SendInput 直调）；其他平台报错 |
| ddddocr | CAPTCHA 检测到即暂停+控制台告警，等人处理 |

## 六、风险与边界

- 本工具**违反**游戏 ToS（一切外置输入自动化均违规），使用即有封号风险——人因模型只是降低统计识别概率，**不等于零风险**。
- 断线重登钩子故意留空（`hooks.py`）：框架不保管账号密码，重登逻辑自己写。
- 不做、不教绕过 NCGuard / VIOLET 的客户端检测——本工具没有注入面可检测。

## 交流群

**Telegram 交流群：[https://t.me/jiaoliuqunsbl](https://t.me/jiaoliuqunsbl)** —— 问题反馈、偏移更新、参数调优讨论都在群里。

## 七、License

MIT（同仓库 LICENSE 文件）。免费，无卡密，无后门，欢迎 fork 改进人因参数。

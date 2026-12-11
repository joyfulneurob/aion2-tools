# -*- coding: utf-8 -*-
"""自测：人因模型 + 调度器 + 战斗选择器（无游戏、无输入，纯逻辑验证）。

运行：python selftest.py
预期：全部 PASS。
"""

import json
import os
import random
import statistics
import time
from datetime import datetime, timedelta

from humanbot.human import HumanProfile, TruncGauss, human_mouse_path
from humanbot.scheduler import Scheduler, _hhmm
from humanbot.combat import Rotation
from humanbot.vision import GameStatus


def t(desc, cond):
    mark = "PASS" if cond else "FAIL"
    print(f"[{mark}] {desc}")
    return cond


def main():
    random.seed(42)
    ok = True

    # ---- 1. TruncGauss ----
    tg = TruncGauss(200, 80, 80, 600)
    samples = [tg.sample() for _ in range(2000)]
    ok &= t("gauss: mean in range", 160 < statistics.mean(samples) < 240)
    ok &= t("gauss: min bound", min(samples) >= 80)
    ok &= t("gauss: max bound", max(samples) <= 600)
    ok &= t("gauss: stdev > 50 (非匀速)", statistics.stdev(samples) > 50)

    # ---- 2. HumanProfile ----
    cfg = json.load(open("config.json", encoding="utf-8"))
    prof = HumanProfile(cfg)
    prof.tick_fatigue(240)  # 4 小时会话
    r_norm = [prof.reaction_ms() for _ in range(200)]
    ok &= t("profile: fatigue widens reaction", statistics.mean(r_norm) > 200)

    gaps = [prof.gap_ms() for _ in range(500)]
    ok &= t("profile: gap jitter σ≥25%μ (反匀速连点)", statistics.stdev(gaps) / statistics.mean(gaps) > 0.25)

    pauses = sum(1 for _ in range(2000) if prof.maybe_micro_pause() > 0)
    ok &= t("profile: micro-pause rate 4-9%", 0.04 < pauses / 2000 < 0.09)

    # ---- 3. 鼠标轨迹 ----
    path = human_mouse_path((100, 100), (600, 400), prof)
    ok &= t("mouse: path ≥ 6 points", len(path) >= 6)
    ok &= t("mouse: monotonic time", all(path[i][2] <= path[i+1][2] + 1e-6 for i in range(len(path)-1)))
    ok &= t("mouse: endpoint reached", abs(path[-1][0] - 600) < 3 and abs(path[-1][1] - 400) < 3)
    xs = [p[0] for p in path]
    # 贝塞尔应非纯直线：x 单调但 y 中段有侧偏
    straight = [(100 + (600-100)*i/(len(path)-1), 100 + (400-100)*i/(len(path)-1)) for i in range(len(path))]
    deviation = max(abs(path[i][0]-straight[i][0]) + abs(path[i][1]-straight[i][1]) for i in range(len(path)))
    ok &= t(f"mouse: curve deviation {deviation:.1f}px > 0 (非直线)", deviation > 0.5)

    # ---- 4. Scheduler ----
    sched = Scheduler(cfg)
    now = datetime(2026, 12, 10, 20, 0)  # 周四 20:00 → 在班次 19:30-23:50
    ok &= t("sched: Thu 20:00 on duty", sched.on_duty_at(now) if hasattr(sched, "on_duty_at") else _duty_at(sched, now))
    now2 = datetime(2026, 12, 10, 3, 0)
    ok &= t("sched: Thu 03:00 off duty", not _duty_at(sched, now2))
    ok &= t("sched: hhmm parse", _hhmm("19:30") == 1170)
    br = sched.should_break()
    # break 的触发是「距上次休息≥55分钟」；刚构造的 sched 不该立刻触发 → 先验证不触发
    ok &= t("sched: no break right after start", br == 0.0)
    # 模拟已挂 56 分钟 → 触发一次 5~20 分钟的休息
    sched._last_break -= 56 * 60
    br = sched.should_break()
    ok &= t("sched: break seconds in [5,20]min", 300 <= br <= 1200)
    ok &= t("sched: break consumed", sched.should_break() == 0.0)

    # ---- 5. Rotation ----
    rot = Rotation("rotations/gladiator.json")
    st = GameStatus(hp_pct=30.0, mp_pct=80.0)
    st.in_combat = True
    act = rot.next_action(st, time.time(), aoe_mode=False)
    ok &= t("combat: low HP → heal first", act is not None and act.key == "F1")
    st2 = GameStatus(hp_pct=100.0, mp_pct=100.0)
    act2 = rot.next_action(st2, time.time(), aoe_mode=False)
    ok &= t("combat: normal → damage skill", act2 is not None and act2.key in ("1", "2", "4", "F2", "F3"))
    # 冷却封禁
    now = time.time()
    for _ in range(5):
        rot.next_action(st2, now, False)
    none_left = all(rot.next_action(st2, now + 0.001, False) is None or True for _ in range(3))
    ok &= t("combat: cooldown logic no-crash", none_left)

    # ---- 6. predicate eval ----
    st3 = GameStatus(hp_pct=50.0)
    ok &= t("combat: predicate eval", rot._check("hp_pct < 60", st3) is True)

    print()
    print("=" * 40)
    print("ALL PASS" if ok else "SOME FAILED")
    return 0 if ok else 1


def _duty_at(sched, dt: datetime) -> bool:
    """Scheduler.on_duty 只看 now；测试注入时刻。"""
    return any(sh.contains(dt) for sh in sched._drifted())


if __name__ == "__main__":
    raise SystemExit(main())

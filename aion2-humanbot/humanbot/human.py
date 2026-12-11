# -*- coding: utf-8 -*-
"""人因模型：一切「像人」的来源。

设计要点（对应调研报告 §二/§四——官方打击重心是行为画像，不是客户端免杀）：
1. 输入节奏高斯化：连点间隔 σ ≥ 25% 均值，杜绝匀速连点（匀速是 aion.onl 类产品的最大破绽）
2. 反应延迟：视觉判定 → 首个输入之间 80~600ms 随机（人类视觉-动作延迟 ~200ms）
3. 微停顿：每动作 6% 概率插入 0.4~6s（人发呆/看手机）
4. 走神：每分钟 8% 概率 8~90s（人类挂机不可能连续无停顿）
5. 路径贝塞尔化 + 35% 概率过冲回拉（直线匀速鼠标轨迹是行为检测的第一特征）
6. 作息调度：只在配置的班次跑，55 分钟休 5~20 分钟（对齐官方「挂机超时强制下线」的画像基线）
"""

import math
import random
import time


class TruncGauss:
    """截断正态分布参数包。"""

    __slots__ = ("mean", "sigma", "min", "max")

    def __init__(self, mean, sigma, lo, hi):
        self.mean = mean
        self.sigma = sigma
        self.min = lo
        self.max = hi

    @classmethod
    def from_dict(cls, d: dict):
        return cls(d["mean"], d["sigma"], d["min"], d["max"])

    def sample(self) -> float:
        # Box-Muller + 拒绝截断；sigma<=0 时退化为常数
        if self.sigma <= 0:
            return self.mean
        for _ in range(16):
            u1 = random.random() or 1e-9
            u2 = random.random()
            z = math.sqrt(-2.0 * math.log(u1)) * math.cos(2.0 * math.pi * u2)
            v = self.mean + z * self.sigma
            if self.min <= v <= self.max:
                return v
        return max(self.min, min(self.max, self.mean))

    def ms(self) -> float:
        return self.sample()


class HumanProfile:
    """一个「人格」的全部时序参数。"""

    def __init__(self, d: dict):
        h = d.get("human", d)
        self.name = h.get("profile", "default")
        self.reaction = TruncGauss.from_dict(h["reaction_ms"])
        self.input_gap = TruncGauss.from_dict(h["input_gap_ms"])
        self.hold_jitter = TruncGauss.from_dict(h["hold_jitter"])
        mp = h.get("micro_pause", {})
        self.micro_pause_prob = mp.get("per_action_prob", 0.05)
        self.micro_pause = TruncGauss.from_dict(mp.get("duration_ms", {"mean": 1500, "sigma": 800, "min": 300, "max": 5000}))
        dt = h.get("distraction", {})
        self.distraction_prob = dt.get("per_min_prob", 0.05)
        self.distraction = TruncGauss.from_dict(dt.get("duration_ms", {"mean": 20000, "sigma": 10000, "min": 5000, "max": 60000}))
        mc = h.get("mouse_curve", {})
        self.overshoot_prob = mc.get("overshoot_prob", 0.3)
        self.overshoot_px = mc.get("overshoot_px", 15)
        # 连续会话内的慢漂移：深夜反应更慢（模拟疲劳）
        self.fatigue_factor = 1.0

    def tick_fatigue(self, session_minutes: float):
        """按会话时长加重延迟（人越玩越慢）。"""
        self.fatigue_factor = 1.0 + min(session_minutes / 240.0, 0.45)

    def reaction_ms(self) -> float:
        return self.reaction.sample() * self.fatigue_factor

    def gap_ms(self) -> float:
        return self.input_gap.sample() * self.fatigue_factor

    def hold_sec(self, base: float) -> float:
        return base + self.hold_jitter.sample()

    def maybe_micro_pause(self) -> float:
        """返回本次动作后应插入的停顿毫秒数（0 = 不停顿）。"""
        if random.random() < self.micro_pause_prob:
            return self.micro_pause.sample()
        return 0.0

    def maybe_distraction(self) -> float:
        """每分钟掷一次的走神（返回毫秒，0 = 不走神）。"""
        if random.random() < self.distraction_prob:
            return self.distraction.sample()
        return 0.0


def bezier_points(p0, p1, p2, n=12):
    """二阶贝塞尔轨迹点（鼠标路径用）。"""
    pts = []
    for i in range(1, n + 1):
        t = i / n
        x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t ** 2 * p2[0]
        y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t ** 2 * p2[1]
        pts.append((x, y))
    return pts


def human_mouse_path(start, target, profile: HumanProfile):
    """生成一次拟人鼠标轨迹：贝塞尔 + 35% 概率过冲再回拉 + 速度缓入缓出。

    返回 [(x, y, dt_ms), ...]：到达该点的累计等待毫秒。
    """
    dist = math.hypot(target[0] - start[0], target[1] - start[1])
    if dist < 2:
        return [(target[0], target[1], 0)]

    pts = []
    # 1) 控制点：垂直于直线方向随机偏移（幅度随距离）
    mx, my = (start[0] + target[0]) / 2, (start[1] + target[1]) / 2
    nx, ny = -(target[1] - start[1]) / dist, (target[0] - start[0]) / dist
    bow = random.uniform(-0.18, 0.18) * dist
    ctrl = (mx + nx * bow, my + ny * bow)
    curve = bezier_points(start, ctrl, target, n=max(6, min(24, int(dist / 25))))
    # 2) 过冲
    if random.random() < profile.overshoot_prob:
        over = (target[0] + nx * profile.overshoot_px * random.uniform(0.5, 1.5),
                target[1] + ny * profile.overshoot_px * random.uniform(0.5, 1.5))
        curve.extend(bezier_points(target, ((target[0] + over[0]) / 2, (target[1] + over[1]) / 2), over, n=4))
        curve.extend(bezier_points(over, ((over[0] + target[0]) / 2, (over[1] + target[1]) / 2), target, n=5))

    # 3) 时间：总时长 ∝ 距离（人手移动 ~ 每像素 1.2~2.5ms）+ 缓入缓出
    #    累加式增量（每段 dt ≥ 0）保证时间基严格单调
    total_ms = dist * random.uniform(1.2, 2.5)
    n = len(curve)
    seg_base = total_ms / n
    t_acc = 0.0
    for i, (x, y) in enumerate(curve):
        # ease-in-out: 前后慢中间快（段耗时系数 0.6~1.4）
        frac = (i + 0.5) / n
        ease = 0.5 - 0.5 * math.cos(math.pi * frac)
        dt = seg_base * (0.6 + 0.8 * ease) * random.uniform(0.85, 1.2)
        t_acc += max(0.5, dt)
        pts.append((x, y, t_acc))
    return pts

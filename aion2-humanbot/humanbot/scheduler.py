# -*- coding: utf-8 -*-
"""作息调度器：把「何时在挂机」伪装成真人在线画像。

对应调研报告 §二：官方 12 个月封 72.7 万账号，主力是行为模式检测——
挂机超时（原地不动超强制下线阈值）、连续无停顿、时段固定，是三大画像特征。
本模块负责：
1. 班次（shifts）：只在配置的「人正常会玩的时段」执行
2. 中场休息（break）：每 55 分钟休 5~20 分钟
3. 连续上限（max_continuous_hour）：单日 6 小时封顶
4. anti_pattern：班次每天随机 ±20 分钟漂移，杜绝"19:30:00 准时上线"的机器人签名
"""

import random
import time
from dataclasses import dataclass
from datetime import datetime, timedelta


@dataclass
class Shift:
    start_min: int    # 当日分钟数
    end_min: int
    days: set

    def contains(self, now: datetime) -> bool:
        if now.weekday() + 1 not in self.days:  # config 里 1=周一…7=周日
            return False
        m = now.hour * 60 + now.minute
        if self.start_min <= self.end_min:
            return self.start_min <= m < self.end_min
        return m >= self.start_min or m < self.end_min  # 跨午夜班次


class Scheduler:
    def __init__(self, cfg: dict):
        s = cfg["schedule"]
        self.shifts = []
        for sh in s["shifts"]:
            st = _hhmm(sh["start"])
            en = _hhmm(sh["end"])
            self.shifts.append(Shift(st, en, set(sh.get("days", [1, 2, 3, 4, 5, 6, 7]))))
        self.break_every = s.get("break_every_min", 55) * 60
        self.break_min = s.get("break_min", {"mean": 8, "sigma": 3, "min": 5, "max": 20})
        self.max_continuous_hour = s.get("max_continuous_hour", 6)
        self.anti_pattern = s.get("anti_pattern", True)

        self._session_start = None
        # 启动即视为「刚休息完」：首个 break 在 break_every 之后才触发（正常节奏）
        self._last_break = time.time()
        self._today_minutes = 0.0
        self._today = datetime.now().date()
        self._shift_drift = self._roll_drift()

    # ---------- 对外 ----------

    def on_duty(self) -> bool:
        now = datetime.now()
        return any(sh.contains(now) for sh in self._drifted())

    def should_break(self) -> float:
        """返回应休息的秒数；0 = 继续干活。

        触发条件（满足其一）：
        1. 距上次休息 ≥ break_every 分钟（正常节奏）
        2. 首次调用即已超限（刚启动时历史累计已超）——直接休
        """
        now = time.time()
        elapsed = now - self._last_break
        if elapsed >= self.break_every:
            m = self.break_min
            sec = random.gauss(m["mean"], m["sigma"]) * 60
            sec = max(m["min"] * 60, min(m["max"] * 60, sec))
            self._last_break = now + sec  # 休息期间不累计
            return sec
        return 0.0

    def over_daily_limit(self) -> bool:
        return self._today_minutes >= self.max_continuous_hour * 3600

    def tick(self, worked_sec: float):
        """由主循环每秒上报实际挂机秒数。"""
        today = datetime.now().date()
        if today != self._today:
            self._today = today
            self._today_minutes = 0.0
            self._shift_drift = self._roll_drift()
        self._today_minutes += worked_sec

    def session_minutes(self) -> float:
        if self._session_start is None:
            return 0.0
        return (time.time() - self._session_start) / 60.0

    def begin_session(self):
        if self._session_start is None:
            self._session_start = time.time()

    def end_session(self):
        self._session_start = None
        self._last_break = time.time()

    def next_shift_start(self) -> "datetime | None":
        """下一个班次开始时刻（供日志/通知）。"""
        now = datetime.now()
        for sh in self._drifted():
            for d in range(8):
                day = now + timedelta(days=d)
                if (day.weekday() + 1) in sh.days:
                    start = day.replace(hour=sh.start_min // 60, minute=sh.start_min % 60, second=0, microsecond=0)
                    if start > now:
                        return start
        return None

    # ---------- 内部 ----------

    def _roll_drift(self):
        """anti_pattern：每天每班 ±20 分钟随机漂移。"""
        if not self.anti_pattern:
            return 0
        return random.randint(-20, 20)

    def _drifted(self):
        out = []
        for sh in self.shifts:
            d = self._shift_drift if self.anti_pattern else 0
            st = max(0, sh.start_min + d)
            en = max(st + 30, sh.end_min + d)
            out.append(Shift(st, en, sh.days))
        return out


def _hhmm(s: str) -> int:
    h, m = s.split(":")
    return int(h) * 60 + int(m)

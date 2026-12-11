# -*- coding: utf-8 -*-
"""战斗循环执行器：按职业 rotation 配置出招，节奏全部走人因模型。

设计要点：
1. rotation 是数据（rotations/*.json），执行器是引擎——新职业=新 JSON，不改代码
2. 每个 action 的判定（predicate）由 GameStatus 驱动：hp_pct / mp_pct / target_groggy
3. 冷却用本地时间轴（不读游戏内存，纯视觉框架的一致性）
4. 出招间隔 = max(技能冷却, 人因 gap)——杜绝匀速连点
"""

import json
import os
import random
import time
from dataclasses import dataclass

from .human import HumanProfile
from .input import InputBackend
from .vision import GameStatus


@dataclass
class RotationStep:
    name: str
    key: str
    predicate: str
    cooldown: float


class Rotation:
    def __init__(self, path: str):
        with open(path, "r", encoding="utf-8") as f:
            d = json.load(f)
        self.cls = d.get("class", "Unknown")
        self.aoe_threshold = d.get("aoe_threshold_mobs", 3)
        self.steps = [RotationStep(s["name"], str(s["key"]), s.get("predicate", "always"),
                                   float(s.get("cooldown", 0))) for s in d["steps"]]
        self.single = d.get("single_target", [])
        self.aoe = d.get("aoe", [])
        self.finisher = d.get("finisher", {})
        self._ready_at = {s.name: 0.0 for s in self.steps}

    def next_action(self, st: GameStatus, now: float, aoe_mode: bool):
        """选出下一个应释放的技能。返回 RotationStep 或 None（全冷却）。"""
        pool = []
        for s in self.steps:
            if self._ready_at[s.name] > now:
                continue
            if not self._check(s.predicate, st):
                continue
            if aoe_mode and self.aoe and s.key not in self.aoe and s.key not in ("F1", "F2"):
                continue
            if (not aoe_mode) and self.single and s.key in self.aoe and s.key not in self.single:
                continue
            pool.append(s)
        if not pool:
            return None
        # 优先级（升序取 [0]）：保命键 F1 最先 > predicate 命中的非 always > 普通 > 随机
        pool.sort(key=lambda s: (not s.key.startswith("F1"),
                                 s.predicate == "always",
                                 random.random()))
        top = pool[0]
        self._ready_at[top.name] = now + top.cooldown
        return top

    def _check(self, pred: str, st: GameStatus) -> bool:
        if pred == "always":
            return True
        try:
            env = {"hp_pct": st.hp_pct, "mp_pct": st.mp_pct, "cp_pct": 100.0,
                   "target_groggy": st.in_combat, "__builtins__": {}}
            return bool(eval(pred, {"__builtins__": {}}, env))  # noqa: S307 —— 配置来自本地 rotation 文件
        except Exception:  # noqa: BLE001
            return False


class CombatLoop:
    """一轮战斗的循环体（target 在 → 出招；target 丢 → 结束返回）。"""

    def __init__(self, backend: InputBackend, profile: HumanProfile, rotation: Rotation, cfg: dict):
        self.b = backend
        self.p = profile
        self.r = rotation
        self.combat_timeout = cfg["combat"].get("combat_timeout_sec", 45)
        self.heal_pct = cfg["combat"].get("heal_percent", 45)

    def fight(self, st_provider, select_target, loot=None) -> bool:
        """st_provider(): GameStatus；select_target(): 无目标时重新选目标（注入按 Tab/点击）。

        返回 True = 战斗完成；False = 超时/异常退出。
        """
        t0 = time.time()
        while time.time() - t0 < self.combat_timeout:
            st = st_provider()

            if st.captcha or st.disconnect:
                return False

            if not st.has_target:
                # 目标已死 → 拾取 → 结束本轮
                if loot:
                    self._loot(loot)
                return True

            if st.hp_pct < self.heal_pct:
                self.b.key_tap("F1")  # 回血（rotation 里也有 predicate 兜底）

            step = self.r.next_action(st, time.time(), aoe_mode=False)
            if step:
                self.b.key_tap(step.key)
            else:
                # 全冷却：左右键兜底（平砍），带人因节奏
                self.b.click(button="left" if random.random() < 0.7 else "right")
        return False  # 超时

    def _loot(self, loot_cfg):
        """拾取：地面掉落区随机点位点击（不做固定坐标——行为画像点）。"""
        r = loot_cfg.get("loot_radius_px", 240) if isinstance(loot_cfg, dict) else 240
        for _ in range(random.randint(2, 4)):
            dx = random.randint(-r, r)
            dy = random.randint(-r // 2, r // 2)
            self.b.click(640 + dx, 400 + dy, button="right")
            time.sleep(random.uniform(0.3, 0.8))


def load_rotation(path: str) -> Rotation:
    if not os.path.exists(path):
        raise FileNotFoundError(f"rotation file missing: {path} (see rotations/ for examples)")
    return Rotation(path)

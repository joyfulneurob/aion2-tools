# -*- coding: utf-8 -*-
"""主循环：调度 → 视觉 → 战斗 → 恢复 的总装。

用法：
    python main.py                 # 读取同目录 config.json
    python main.py --config x.json --dry-run

F12 = panic（全局热键，立即冻结所有输入，只退出不清理）
"""

import argparse
import json
import os
import random
import signal
import sys
import time
from datetime import datetime

from humanbot.human import HumanProfile
from humanbot.input import InputBackend
from humanbot.vision import (Screen, StatusDetector, WindowRect,
                             client_rect, find_window, focus_window)
from humanbot.scheduler import Scheduler
from humanbot.combat import CombatLoop, load_rotation
from humanbot.captcha import CaptchaHandler
from humanbot.logging_util import Logger


class HumanBot:
    def __init__(self, cfg: dict, dry_run: bool = False):
        self.cfg = cfg
        self.dry = dry_run
        self.log = Logger(cfg["logging"]["dir"], cfg["logging"]["level"])
        self.profile = HumanProfile(cfg)
        self.backend = InputBackend(self.profile, api="win32" if sys.platform == "win32" else "pyautogui")
        self.sched = Scheduler(cfg)
        self.detector = StatusDetector(cfg)
        self.captcha = CaptchaHandler(cfg["recovery"].get("captcha", "pause_and_notify"),
                                      cfg["logging"]["dir"])
        self.rotation = load_rotation(cfg["combat"]["rotation_file"])
        self.combat = CombatLoop(self.backend, self.profile, self.rotation, cfg)
        self.running = False
        self.hwnd = None
        self.screen = None

    # ---------- 生命周期 ----------

    def attach(self) -> bool:
        title = self.cfg["game"]["window_title"]
        for _ in range(self.cfg["game"].get("launch_wait_sec", 120)):
            self.hwnd = find_window(title)
            if self.hwnd:
                break
            time.sleep(1)
        if not self.hwnd:
            self.log.error(f"window '{title}' not found")
            return False
        rect = client_rect(self.hwnd)
        self.screen = Screen(rect)
        focus_window(self.hwnd)
        self.log.info(f"attached hwnd=0x{self.hwnd:X} client={rect.w}x{rect.h}")
        return True

    def start(self):
        self.running = True
        self.sched.begin_session()
        self.log.info("started")

    def stop(self, reason="user"):
        self.running = False
        self.sched.end_session()
        self.log.info(f"stopped: {reason}")

    # ---------- 单帧 ----------

    def frame(self):
        # 1) 截屏
        img = self.screen.grab()
        if img is None:
            return
        rect = client_rect(self.hwnd)
        st = self.detector.read(rect, img)

        # 2) 异常态处理
        if st.captcha:
            self.log.warn("guardian captcha detected — pausing")
            ok = self.captcha.handle(img, notifier=self.log.warn)
            if not ok:
                # 等人工解决（轮询状态消失，最多 5 分钟）
                t0 = time.time()
                while time.time() - t0 < 300 and self.running:
                    img2 = self.screen.grab()
                    st2 = self.detector.read(rect, img2)
                    if not st2.captcha:
                        self.log.info("captcha solved by user")
                        return
                    time.sleep(1)
                self.stop("captcha timeout")
            return
        if st.disconnect:
            self.log.warn("disconnected — auto relogin path (config recovery.disconnect)")
            # relogin 策略：交给 user 脚本钩子（hooks/relogin.py），框架不写死账号密码
            from humanbot import hooks
            hooks.on_disconnect(self.log)
            return

        # 3) 有目标 → 打
        if st.has_target:
            self.combat.fight(
                st_provider=lambda: self.detector.read(client_rect(self.hwnd), self.screen.grab()),
                select_target=lambda: self.backend.key_tap("TAB"),
                loot=self.cfg["combat"],
            )
        else:
            # 无目标：偶尔 Tab 选目标（人也会这么干）
            if random.random() < 0.4:
                self.backend.key_tap("TAB")

    # ---------- 主循环 ----------

    def run(self):
        if not self.attach():
            return 1
        self.start()
        worked_last_sec = 0.0
        try:
            while self.running:
                now = datetime.now()
                # 作息
                if not self.sched.on_duty():
                    nxt = self.sched.next_shift_start()
                    self.log.info(f"off duty; next shift ~ {nxt}")
                    time.sleep(60)
                    continue
                if self.sched.over_daily_limit():
                    self.log.info("daily limit reached — sleeping till tomorrow")
                    time.sleep(3600)
                    continue
                brk = self.sched.should_break()
                if brk > 0:
                    self.log.info(f"break {brk/60:.1f} min (anti-pattern)")
                    # 休息=挂起输入但不退出（角色可站安全区）
                    time.sleep(brk)
                    continue

                # 疲劳更新
                self.profile.tick_fatigue(self.sched.session_minutes())

                # 走神掷点（每分钟一次量级）
                dist = self.profile.maybe_distraction()
                if dist > 0:
                    self.log.info(f"distraction {dist/1000:.1f}s (human-like)")
                    time.sleep(dist / 1000.0)

                if self.dry:
                    self.log.info("dry-run frame skipped input")
                    time.sleep(1)
                else:
                    self.frame()

                self.sched.tick(1.0)
                time.sleep(0.2)
        except KeyboardInterrupt:
            self.stop("ctrl-c")
        return 0


def main():
    ap = argparse.ArgumentParser(description="Aion2-HumanBot — human-behavior automation framework")
    ap.add_argument("--config", default="config.json")
    ap.add_argument("--dry-run", action="store_true", help="no input, vision+schedule only")
    args = ap.parse_args()

    with open(args.config, "r", encoding="utf-8") as f:
        cfg = json.load(f)

    bot = HumanBot(cfg, dry_run=args.dry_run)

    def panic(sig, frm):
        bot.stop(f"signal {sig}")

    signal.signal(signal.SIGINT, panic)
    sys.exit(bot.run())


if __name__ == "__main__":
    main()

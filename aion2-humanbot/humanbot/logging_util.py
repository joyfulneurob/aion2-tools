# -*- coding: utf-8 -*-
"""日志器：轮转文件 + 控制台，anomaly 自动截图的落盘入口。"""

import os
import sys
import time

_LEVELS = {"debug": 10, "info": 20, "warn": 30, "error": 40}


class Logger:
    def __init__(self, dirpath: str = "logs", level: str = "info"):
        self.dir = dirpath
        self.level = _LEVELS.get(level, 20)
        os.makedirs(self.dir, exist_ok=True)
        self.path = os.path.join(self.dir, time.strftime("bot-%Y%m%d.log"))
        self._fh = open(self.path, "a", encoding="utf-8")

    def _write(self, lv: str, msg: str):
        if _LEVELS[lv] < self.level:
            return
        line = f"{time.strftime('%H:%M:%S')} [{lv}] {msg}"
        print(line)
        self._fh.write(line + "\n")
        self._fh.flush()

    def debug(self, m): self._write("debug", m)
    def info(self, m): self._write("info", m)
    def warn(self, m): self._write("warn", m)
    def error(self, m): self._write("error", m)

    def screenshot(self, img, tag: str = "anomaly"):
        """异常截图。img 为 BGR ndarray。"""
        try:
            import cv2
            p = os.path.join(self.dir, f"{tag}-{time.strftime('%Y%m%d-%H%M%S')}.png")
            cv2.imwrite(p, img)
            return p
        except ImportError:
            return None

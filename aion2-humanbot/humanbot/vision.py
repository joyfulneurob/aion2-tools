# -*- coding: utf-8 -*-
"""视觉层：窗口定位 + 屏幕采集 + 状态判定（血条/HP/MP、目标存在、CAPTCHA 出现）。

设计要点：
1. mss（可选）> PIL.ImageGrab 兜底——依赖缺失自动降级
2. 所有判定基于「窗口客户区相对坐标」+ 比例换算（基准 1280x720），不锁分辨率
3. 模板匹配用自带的 NCC 实现（numpy），不强依赖 OpenCV——匹配模板由用户截取后放入 templates/
4. 窗口前置：用 Win32 SetWindowPos 恢复最小化并置前（不改变游戏全屏状态）
"""

import ctypes
import math
import os
import random
import time
from dataclasses import dataclass

try:
    import mss
    import mss.tools
    HAS_MSS = True
except ImportError:
    HAS_MSS = False

try:
    import numpy as np
    HAS_NUMPY = True
except ImportError:
    HAS_NUMPY = False

try:
    import cv2
    HAS_CV2 = True
except ImportError:
    HAS_CV2 = False


# ---------------- Win32 窗口 ----------------

user32 = ctypes.windll.user32 if os.name == "nt" else None

GW_CHILD = 0x05
SW_RESTORE = 9
SWP_NOMOVE = 0x0002
SWP_NOSIZE = 0x0001
SWP_SHOWWINDOW = 0x0040


@dataclass
class WindowRect:
    left: int
    top: int
    right: int
    bottom: int

    @property
    def w(self):
        return self.right - self.left

    @property
    def h(self):
        return self.bottom - self.top

    @property
    def cx(self):
        return (self.left + self.right) // 2

    @property
    def cy(self):
        return (self.top + self.bottom) // 2


def find_window(title_keyword: str):
    """按标题关键词找窗口句柄（枚举顶层窗口）。返回 hwnd 或 None。"""
    if not user32:
        return None
    result = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def cb(hwnd, _):
        n = user32.GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(n + 1)
        user32.GetWindowTextW(hwnd, buf, n + 1)
        if title_keyword.lower() in buf.value.lower() and user32.IsWindowVisible(hwnd):
            result.append(hwnd)
        return True

    user32.EnumWindows(cb, 0)
    return result[0] if result else None


def client_rect(hwnd) -> WindowRect:
    """客户区屏幕坐标（ClientToScreen 修正）。"""
    cr = ctypes.wintypes.RECT() if hasattr(ctypes, "wintypes") else None
    import ctypes.wintypes as wt
    cr = wt.RECT()
    user32.GetClientRect(hwnd, ctypes.byref(cr))
    pt = wt.POINT(0, 0)
    user32.ClientToScreen(hwnd, ctypes.byref(pt))
    return WindowRect(pt.x + cr.left, pt.y + cr.top, pt.x + cr.right, pt.y + cr.bottom)


def focus_window(hwnd):
    """恢复最小化并置前（不抢焦点太狠：SW_RESTORE + TOPMOST 一瞬间）。"""
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, SW_RESTORE)
        time.sleep(0.4)
    user32.SetForegroundWindow(hwnd)


# ---------------- 截屏 ----------------

class Screen:
    def __init__(self, rect: WindowRect):
        self.rect = rect

    def grab(self) -> "np.ndarray | None":
        """截窗口客户区，返回 BGR ndarray。"""
        if HAS_MSS:
            with mss.mss() as sct:
                box = {"left": self.rect.left, "top": self.rect.top,
                       "width": self.rect.w, "height": self.rect.h}
                img = np.array(sct.grab(box))[:, :, :3]  # BGRA→BGR
                return img
        # PIL 兜底
        from PIL import ImageGrab
        img = ImageGrab.grab(bbox=(self.rect.left, self.rect.top, self.rect.right, self.rect.bottom))
        return np.array(img)[:, :, ::-1]  # RGB→BGR


# ---------------- 模板与状态判定 ----------------

def load_template(path: str):
    if HAS_CV2:
        return cv2.imread(path)
    raise RuntimeError("opencv-python required for templates")


class TemplateMatch:
    """NCC 模板匹配（numpy 实现；有 OpenCV 时直接走 cv2.matchTemplate）。"""

    @staticmethod
    def find(screen: "np.ndarray", tpl: "np.ndarray", threshold: float = 0.82):
        """返回最佳匹配 (x, y, score) 或 None。screen/tpl 均为灰度。"""
        if HAS_CV2:
            res = cv2.matchTemplate(screen, tpl, cv2.TM_CCOEFF_NORMED)
            _, max_v, _, max_loc = cv2.minMaxLoc(res)
            if max_v >= threshold:
                return (max_loc[0], max_loc[1], max_v)
            return None
        # numpy NCC
        sh, sw = screen.shape[:2]
        th, tw = tpl.shape[:2]
        if sh < th or sw < tw:
            return None
        t = tpl.astype("float64")
        t_mean = t.mean()
        t0 = t - t_mean
        t_norm = math.sqrt((t0 * t0).sum())
        if t_norm < 1e-9:
            return None
        best = (0, 0, 0.0)
        step = max(1, min(th, tw) // 24)  # 粗扫加速
        for y in range(0, sh - th, step):
            for x in range(0, sw - tw, step):
                patch = screen[y:y + th, x:x + tw].astype("float64")
                p_mean = patch.mean()
                p0 = patch - p_mean
                denom = t_norm * math.sqrt((p0 * p0).sum())
                if denom < 1e-9:
                    continue
                score = float((t0 * p0).sum() / denom)
                if score > best[2]:
                    best = (x, y, score)
        if best[2] >= threshold:
            return best
        return None


@dataclass
class GameStatus:
    in_combat: bool = False
    has_target: bool = False
    hp_pct: float = 100.0
    mp_pct: float = 100.0
    captcha: bool = False
    disconnect: bool = False
    death: bool = False
    diag: str = ""


class StatusDetector:
    """血条/状态判定：像素带采样（比模板稳：血条只是条形纯色区域）。

    挂点（1280x720 基准，可在 config 覆盖）：
      hp_bar: (300, 695)-(760, 703)   玩家血条
      mp_bar: (300, 708)-(760, 716)   玩家蓝条
      target_frame: (880, 60)-(1140, 110) 目标框存在区
      captcha_zone: (440, 240)-(840, 480) 守护者验证出现区
    颜色按 AION2 UI 默认：HP 红、MP 蓝；实际值以模板校准（calibrate.py）
    """

    HP_COLOR = (200, 40, 40)      # BGR
    MP_COLOR = (40, 70, 200)
    HP_MISSING = (30, 25, 28)
    CAPTCHA_DARK_RATIO = 0.35     # 验证码区突然出现大面积深色模态背景

    def __init__(self, config: dict):
        self.cfg = config
        base_w, base_h = config["game"]["resolution_base"]
        self.base = (base_w, base_h)

    def _scale(self, x, y):
        """按当前窗口尺寸换算基准坐标。rect 由调用方传入。"""
        return x, y  # 由 _zone() 内部做缩放

    def _zone(self, rect: WindowRect, x0, y0, x1, y1):
        """基准坐标 → 当前窗口实际坐标带。"""
        sx = rect.w / self.base[0]
        sy = rect.h / self.base[1]
        return (int(x0 * sx), int(y0 * sy), int(x1 * sx), int(y1 * sy))

    def read(self, rect: WindowRect, screen) -> GameStatus:
        st = GameStatus()
        try:
            self._bars(rect, screen, st)
            self._target(rect, screen, st)
            self._captcha(rect, screen, st)
            self._disconnect(rect, screen, st)
        except Exception as e:  # noqa: BLE001 —— 视觉层任何异常都不能杀循环
            st.diag = f"vision: {e}"
        return st

    def _bars(self, rect, screen, st):
        # 血条：颜色占比 → 百分比（红色像素列扫）
        x0, y0, x1, y1 = self._zone(rect, 300, 695, 760, 703)
        bar = screen[y0:y1, x0:x1]
        if bar.size == 0:
            return
        col_has_hp = []
        for cx in range(bar.shape[1]):
            col = bar[:, cx, :].astype(int)
            d = abs(col[:, 0] - self.HP_COLOR[0]) + abs(col[:, 1] - self.HP_COLOR[1]) + abs(col[:, 2] - self.HP_COLOR[2])
            col_has_hp.append((d < 120).sum() > bar.shape[0] * 0.4)
        if col_has_hp:
            st.hp_pct = 100.0 * sum(col_has_hp) / len(col_has_hp)
        # MP 同理
        x0, y0, x1, y1 = self._zone(rect, 300, 708, 760, 716)
        bar = screen[y0:y1, x0:x1]
        if bar.size:
            col_has_mp = []
            for cx in range(bar.shape[1]):
                col = bar[:, cx, :].astype(int)
                d = abs(col[:, 0] - self.MP_COLOR[0]) + abs(col[:, 1] - self.MP_COLOR[1]) + abs(col[:, 2] - self.MP_COLOR[2])
                col_has_mp.append((d < 120).sum() > bar.shape[0] * 0.4)
            if col_has_mp:
                st.mp_pct = 100.0 * sum(col_has_mp) / len(col_has_mp)

    def _target(self, rect, screen, st):
        # 目标框：右上区域存在高亮边框像素（金色/白色描边）
        x0, y0, x1, y1 = self._zone(rect, 880, 60, 1140, 110)
        zone = screen[y0:y1, x0:x1]
        if zone.size == 0:
            return
        bright = ((zone[:, :, :3].astype(int).max(axis=2) > 200)).mean()
        st.has_target = bright > 0.12
        st.in_combat = st.has_target and st.hp_pct < 99.5

    def _captcha(self, rect, screen, st):
        # 守护者验证：模态暗背景 + 中央亮框
        x0, y0, x1, y1 = self._zone(rect, 440, 240, 840, 480)
        zone = screen[y0:y1, x0:x1]
        if zone.size == 0:
            return
        gray = zone[:, :, :3].astype(int).mean(axis=2)
        dark = (gray < 60).mean()
        bright = (gray > 180).mean()
        st.captcha = dark > self.CAPTCHA_DARK_RATIO and bright > 0.02

    def _disconnect(self, rect, screen, st):
        # 掉线：画面近全黑 + 中央文本
        x0, y0, x1, y1 = self._zone(rect, 440, 300, 840, 420)
        zone = screen[y0:y1, x0:x1]
        if zone.size == 0:
            return
        gray = zone[:, :, :3].astype(int).mean(axis=2)
        st.disconnect = (gray < 25).mean() > 0.85

# -*- coding: utf-8 -*-
"""输入后端：Win32 SendInput 直调（ctypes，零第三方依赖）+ 兜底 pyautogui。

设计要点：
1. Windows 上优先 SendInput（SCA__N_ 结构真实注入，驱动层看到的与物理键盘一致）
2. 鼠标移动走 HumanProfile 生成的轨迹（human.human_mouse_path），逐点带时基
3. 所有公共接口内部已含人因延迟（gap/hold 抖动）——调用方不需要自己 sleep
4. panic 键 F12 全局注册（热键层），随时人工接管
"""

import ctypes
import ctypes.wintypes as wt
import math
import random
import sys
import time

from .human import HumanProfile

# ---------------- Win32 SendInput ----------------

INPUT_MOUSE = 0
INPUT_KEYBOARD = 1

KEYEVENTF_KEYUP = 0x0002
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_ABSOLUTE = 0x8000

VK_F12 = 0x7B
VK_MAP = {
    "F1": 0x70, "F2": 0x71, "F3": 0x72, "F4": 0x73, "F5": 0x74, "F6": 0x75,
    "F7": 0x76, "F8": 0x77, "F9": 0x78, "F10": 0x79, "F11": 0x7A, "F12": 0x7B,
    "TAB": 0x09, "SPACE": 0x20, "ENTER": 0x0D, "ESC": 0x1B, "SHIFT": 0x10,
    "CTRL": 0x11, "ALT": 0x12,
}
for _i in range(1, 10):
    VK_MAP[str(_i)] = 0x30 + _i  # '1'..'9' → 0x31..0x39
for _c in "abcdefghijklmnopqrstuvwxyz":
    VK_MAP[_c.upper()] = ord(_c.upper())

ULONG_PTR = ctypes.c_size_t


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wt.LONG), ("dy", wt.LONG),
                ("mouseData", wt.DWORD), ("dwFlags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wt.WORD), ("wScan", wt.WORD),
                ("dwFlags", wt.DWORD), ("time", wt.DWORD),
                ("dwExtraInfo", ULONG_PTR)]


class _INPUTunion(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wt.DWORD), ("union", _INPUTunion)]


def _send(*inputs: INPUT) -> bool:
    n = len(inputs)
    arr = (INPUT * n)(*inputs)
    sent = ctypes.windll.user32.SendInput(n, arr, ctypes.sizeof(INPUT))
    return sent == n


def _mouse(flags, dx=0, dy=0):
    return INPUT(wintype=INPUT_MOUSE, union=_INPUTunion(mi=MOUSEINPUT(dx, dy, 0, flags, 0, 0)))


def _key(vk, up=False):
    flags = KEYEVENTF_KEYUP if up else 0
    return INPUT(wintype=INPUT_KEYBOARD, union=_INPUTunion(ki=KEYBDINPUT(vk, 0, flags, 0, 0)))


# 包装：给 INPUT 构造加 wintype 关键字支持
def INPUT(wintype, union):  # noqa: N802 —— 与 Win32 API 同名
    obj = _INPUT_STRUCT()
    obj.type = wintype
    obj.union = union
    return obj


_INPUT_STRUCT = None


def _init_structs():
    global _INPUT_STRUCT
    _INPUT_STRUCT = ctypes.Structure  # placeholder，实际由上面的类完成


class InputBackend:
    """统一输入接口。api = 'win32' 或 'pyautogui'（自动探测）。"""

    def __init__(self, profile: HumanProfile, api: str = "auto"):
        self.p = profile
        self.api = api
        self._pyautogui = None
        if api == "auto":
            self.api = "win32" if sys.platform == "win32" else "pyautogui"

    # ---------- 基础 ----------

    def sleep_human(self, ms: float):
        """带轻抖动的等待（内部用：等待本身不该是精确值）。"""
        if ms <= 0:
            return
        jitter = ms * random.uniform(0.85, 1.18)
        time.sleep(jitter / 1000.0)

    # ---------- 键盘 ----------

    def key_tap(self, key: str, repeats: int = 1):
        """拟人按键：按下保持（带抖动）→ 抬起 → 间隔。"""
        vk = VK_MAP.get(key.upper())
        for r in range(repeats):
            hold = self.p.hold_sec(random.uniform(0.06, 0.11))
            if self.api == "win32":
                _send(_key(vk, False))
                time.sleep(hold)
                _send(_key(vk, True))
            else:
                self._ensure_pyautogui()
                self._pyautogui.press(key)
            if r + 1 < repeats:
                self.sleep_human(self.p.gap_ms())
        self._post_action()

    def key_hold(self, key: str, sec: float):
        """长按（蓄力/移动）。"""
        vk = VK_MAP.get(key.upper())
        hold = self.p.hold_sec(sec)
        if self.api == "win32":
            _send(_key(vk, False))
            time.sleep(hold)
            _send(_key(vk, True))
        else:
            self._ensure_pyautogui()
            self._pyautogui.keyDown(key)
            time.sleep(hold)
            self._pyautogui.keyUp(key)
        self._post_action()

    # ---------- 鼠标 ----------

    def cursor_pos(self):
        pt = wt.POINT()
        ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
        return (pt.x, pt.y)

    def move_to(self, x: int, y: int):
        """拟人移动：贝塞尔轨迹 + 逐点到达。"""
        if self.api == "win32":
            from .human import human_mouse_path
            start = self.cursor_pos()
            path = human_mouse_path(start, (x, y), self.p)
            for (px, py, dt) in path:
                nx, ny = int(round(px)), int(round(py))
                norm = _abs_to_norm(nx, ny)
                ctypes.windll.user32.SetCursorPos(nx, ny)
                time.sleep(dt / 1000.0)
        else:
            self._ensure_pyautogui()
            self._pyautogui.moveTo(x, y, duration=random.uniform(0.15, 0.45))
        self._post_action()

    def click(self, x: int = None, y: int = None, button: str = "left", double: bool = False):
        """拟人点击：先移动到位 → 反应延迟 → 按下/抬起（含双击的间隔抖动）。"""
        if x is not None and y is not None:
            self.move_to(x, y)
        # 反应延迟（视觉确认 → 动作）
        self.sleep_human(self.p.reaction_ms())
        down = MOUSEEVENTF_LEFTDOWN if button == "left" else MOUSEEVENTF_RIGHTDOWN
        up = MOUSEEVENTF_LEFTUP if button == "left" else MOUSEEVENTF_RIGHTUP
        times = 2 if double else 1
        for t in range(times):
            hold = self.p.hold_sec(random.uniform(0.05, 0.10))
            if self.api == "win32":
                _send(_mouse(down))
                time.sleep(hold)
                _send(_mouse(up))
            else:
                self._ensure_pyautogui()
                self._pyautogui.click(button=button)
            if t + 1 < times:
                self.sleep_human(self.p.gap_ms() * 0.4)
        self._post_action()

    def wheel(self, delta: int):
        if self.api == "win32":
            mi = MOUSEINPUT(0, 0, delta * 120, 0x0800, 0, 0)  # MOUSEEVENTF_WHEEL
            _send(INPUT(wintype=INPUT_MOUSE, union=_INPUTunion(mi=mi)))
        else:
            self._ensure_pyautogui()
            self._pyautogui.scroll(delta)
        self._post_action()

    # ---------- 内部 ----------

    def _post_action(self):
        """每个动作完成后：掷微停顿（发呆）。"""
        pause = self.p.maybe_micro_pause()
        if pause > 0:
            self.sleep_human(pause)

    def _ensure_pyautogui(self):
        if self._pyautogui is None:
            import pyautogui
            self._pyautogui = pyautogui


def _abs_to_norm(x: int, y: int):
    """SetCursorPos 用屏幕绝对坐标；此函数保留给绝对移动路径需要时使用。"""
    return x, y

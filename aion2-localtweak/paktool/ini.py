# -*- coding: utf-8 -*-
"""ini.py —— GameUserSettings.ini 画质调优器（对应玩家实证「画面设置决定攻速」）。

依据（调研报告 §四 社区信号）：
- 垂直同步必关（VSync 引入输入延迟与帧钳制，直接降低卡刀攻速上限）
- 帧生成器（Frame Generation）让外置宏时序失效——挂机前必关
- 战斗标识/浮动伤害数字关闭可 +5% 输出（渲染负担转移）
- TSR/DLSS/FSR 选择影响帧率稳定性（攻速差 15%）

安全原则：
1. 改前自动备份 <file>.LocalTweak.bak（第一次才备份，保留最原始状态）
2. 只改已知键，未知键不动；Section 缺失时追加
3. 台账记录每次改动（与 pak LooseLayer 同一份 manifest 思路）
"""

import configparser
import os
import shutil
import time

# AION2 常见安装路径下的 ini 相对位置（PURPLE / Steam 两种启动器）
INI_SEARCH = [
    os.path.join(os.environ.get("LOCALAPPDATA", ""), "Aion2", "Saved", "Config", "Windows", "GameUserSettings.ini"),
    os.path.join(os.environ.get("LOCALAPPDATA", ""), "NC", "Aion2", "Saved", "Config", "Windows", "GameUserSettings.ini"),
    os.path.join(os.environ.get("LOCALAPPDATA", ""), "AION2", "Saved", "Config", "Windows", "GameUserSettings.ini"),
    # Steam 版（Steamworks 用户目录形态）
    os.path.join(os.environ.get("LOCALAPPDATA", ""), "Aion2", "Saved", "Config", "WindowsNoEditor", "GameUserSettings.ini"),
]

# 预设：键 → (Section, Option, 值)
PRESETS = {
    # 性能/攻速优先：关 VSync、关帧生成、限 240 帧上限、scalability 全 0-1
    "performance": {
        ("/Script/Engine.GameUserSettings", "bUseVSync"): "False",
        ("/Script/Engine.GameUserSettings", "FrameRateLimit"): "240.000000",
        ("/Script/Engine.GameUserSettings", "bUseFrameGeneration"): "False",       # 帧生成器（宏杀手）
        ("/Script/Engine.GameUserSettings", "bSmoothFrameRate"): "False",
        ("/Script/Engine.GameSettings", "sg.ShadowQuality"): "0",
        ("/Script/Engine.GameSettings", "sg.PostProcessQuality"): "1",
        ("/Script/Engine.GameSettings", "sg.EffectsQuality"): "1",
        ("/Script/Engine.GameSettings", "sg.FoliageQuality"): "0",
        ("/Script/Engine.GameSettings", "sg.ViewDistanceQuality"): "1",           # 视距保 1：挂机需要看见怪
        ("/Script/Engine.GameSettings", "sg.AntiAliasingQuality"): "0",
        ("/Script/Engine.GameSettings", "sg.TextureQuality"): "1",
    },
    # 画质优先：全 3 + 开 VSync（截图/外观党）
    "quality": {
        ("/Script/Engine.GameUserSettings", "bUseVSync"): "True",
        ("/Script/Engine.GameUserSettings", "FrameRateLimit"): "0.000000",
        ("/Script/Engine.GameUserSettings", "bUseFrameGeneration"): "False",
        ("/Script/Engine.GameSettings", "sg.ShadowQuality"): "3",
        ("/Script/Engine.GameSettings", "sg.PostProcessQuality"): "3",
        ("/Script/Engine.GameSettings", "sg.EffectsQuality"): "3",
        ("/Script/Engine.GameSettings", "sg.FoliageQuality"): "3",
        ("/Script/Engine.GameSettings", "sg.ViewDistanceQuality"): "3",
        ("/Script/Engine.GameSettings", "sg.AntiAliasingQuality"): "3",
        ("/Script/Engine.GameSettings", "sg.TextureQuality"): "3",
    },
    # 挂机档：性能 + 限 60 帧省电省 GPU（无人值守长时间运行）
    "afk": {
        ("/Script/Engine.GameUserSettings", "bUseVSync"): "False",
        ("/Script/Engine.GameUserSettings", "FrameRateLimit"): "60.000000",
        ("/Script/Engine.GameUserSettings", "bUseFrameGeneration"): "False",
        ("/Script/Engine.GameSettings", "sg.ShadowQuality"): "0",
        ("/Script/Engine.GameSettings", "sg.PostProcessQuality"): "0",
        ("/Script/Engine.GameSettings", "sg.EffectsQuality"): "0",
        ("/Script/Engine.GameSettings", "sg.FoliageQuality"): "0",
        ("/Script/Engine.GameSettings", "sg.ViewDistanceQuality"): "1",
        ("/Script/Engine.GameSettings", "sg.AntiAliasingQuality"): "0",
        ("/Script/Engine.GameSettings", "sg.TextureQuality"): "1",
    },
}


class IniTweaker:
    def __init__(self, ini_path: str = None):
        if ini_path:
            self.path = ini_path
        else:
            self.path = self._autodetect()
        self.backup_path = self.path + ".LocalTweak.bak" if self.path else None

    @staticmethod
    def _autodetect():
        for p in INI_SEARCH:
            if p and os.path.exists(p):
                return p
        return None

    # ---------- 公共 ----------

    def apply(self, preset_name: str) -> dict:
        """应用预设。返回 {key: old_value}。"""
        if preset_name not in PRESETS:
            raise KeyError(f"unknown preset '{preset_name}'; available: {', '.join(PRESETS)}")
        if not self.path or not os.path.exists(self.path):
            raise FileNotFoundError("GameUserSettings.ini not found; pass --ini explicitly")
        self._backup_once()

        cp = configparser.ConfigParser(strict=False, inline_comment_prefixes=(";", "#"))
        cp.read(self.path, encoding="utf-8")

        changed = {}
        for (section, option), value in PRESETS[preset_name].items():
            old = None
            try:
                old = cp.get(section, option)
            except (configparser.NoSectionError, configparser.NoOptionError):
                if not cp.has_section(section):
                    cp.add_section(section)
            changed[f"{section}|{option}"] = old
            cp.set(section, option, value)

        with open(self.path, "w", encoding="utf-8") as f:
            cp.write(f)
        return changed

    def restore(self) -> bool:
        """回滚到最原始备份。"""
        if self.backup_path and os.path.exists(self.backup_path):
            shutil.copyfile(self.backup_path, self.path)
            return True
        return False

    def current(self) -> dict:
        """读当前生效值（诊断用）。"""
        if not self.path or not os.path.exists(self.path):
            return {}
        cp = configparser.ConfigParser(strict=False)
        cp.read(self.path, encoding="utf-8")
        out = {}
        for preset in PRESETS.values():
            for (section, option) in preset:
                try:
                    out[f"{section}|{option}"] = cp.get(section, option)
                except (configparser.NoSectionError, configparser.NoOptionError):
                    out[f"{section}|{option}"] = None
        return out

    # ---------- 内部 ----------

    def _backup_once(self):
        if self.backup_path and not os.path.exists(self.backup_path):
            shutil.copyfile(self.path, self.backup_path)

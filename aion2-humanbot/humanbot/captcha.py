# -*- coding: utf-8 -*-
"""守护者验证（CAPTCHA）处置。

策略（config recovery.captcha）：
- pause_and_notify（默认）：立即停止一切输入，截图存证，等待人工；防止「验证码期间继续匀速点击」的自杀行为
- auto_solve（可选）：接 OCR 引擎自动识别——预留 ddddocr 接口，引擎未安装自动降级为 pause
"""

import os
import time


class CaptchaHandler:
    def __init__(self, mode: str = "pause_and_notify", log_dir: str = "logs"):
        self.mode = mode
        self.log_dir = log_dir
        os.makedirs(log_dir, exist_ok=True)

    def handle(self, screen_img, notifier=None) -> bool:
        """检测到验证码时调用。返回 True 表示已解决（可继续）；False 表示需人工。"""
        stamp = time.strftime("%Y%m%d-%H%M%S")
        path = os.path.join(self.log_dir, f"captcha-{stamp}.png")
        try:
            if screen_img is not None:
                try:
                    import cv2
                    cv2.imwrite(path, screen_img)
                except ImportError:
                    from PIL import Image
                    Image.fromarray(screen_img[:, :, ::-1]).save(path)
        except Exception as e:  # noqa: BLE001
            print(f"[captcha] save failed: {e}")

        if self.mode == "auto_solve":
            try:
                return self._auto_solve(screen_img)
            except ImportError:
                print("[captcha] OCR engine not installed; falling back to pause_and_notify")

        # pause_and_notify
        if notifier:
            notifier(f"CAPTCHA detected, saved {path} — manual solve required, bot paused")
        print(f"[captcha] PAUSED. solve it in game, then press resume. evidence: {path}")
        return False

    def _auto_solve(self, screen_img) -> bool:
        """自动识别（需要 ddddocr）。默认关闭：识别错误率不可控，错三次锁号得不偿失。"""
        import ddddocr  # 延迟导入
        # 由子类/用户实现具体提交逻辑；本框架只负责「停下来等结果」
        raise NotImplementedError("auto_solve requires a game-specific submit implementation")

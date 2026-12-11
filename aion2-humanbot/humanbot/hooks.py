# -*- coding: utf-8 -*-
"""用户钩子：框架不写死任何账号逻辑。掉线重登 / 选路 / 起号流程都由使用者实现。"""


def on_disconnect(log) -> bool:
    """掉线处理钩子。返回 True 表示已自行重登。

    默认行为：仅告警（不自动重登——把账号密码写进脚本是最差实践，
    且 PURPLE 启动器有 VIOLET 校验，自动化重登需要单独适配）。
    """
    log.warn("on_disconnect: implement me (hooks.py) if you want auto-relogin")
    return False


def on_levelup(log, level: int):
    log.info(f"level {level} reached")


def on_stuck(log) -> str:
    """卡死处理：返回 'release'（回城）/ 'resume' / 'stop'。"""
    return "stop"

# -*- coding: utf-8 -*-
"""camera_lock.json 单镜头字段优先级：顶层导演字段优先，transform 仅作回退。"""

DEFAULT_LOC = (0.0, -400.0, 170.0)
DEFAULT_ROT = (0.0, 90.0, 0.0)
DEFAULT_FOV = 35.0


def shot_transform(shot):
    """→ (loc, rot, fov)；顶层 loc/rot/fov 是导演 compose 的最新值。"""
    tr = shot.get("transform") or {}

    def pick(key, default):
        value = shot.get(key)
        if value is None:
            value = tr.get(key)
        return default if value is None else value

    return pick("loc", DEFAULT_LOC), pick("rot", DEFAULT_ROT), pick("fov", DEFAULT_FOV)

# -*- coding: utf-8 -*-
"""兼容层：三点光实现已迁到 dcc_blender.lighting（共享原语）。

保留本模块路径，避免 s08_light 现有脚本与调用方失效；
新代码直接 from dcc_blender.lighting import ...
"""
import os
import sys

_MV_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
if _MV_ROOT not in sys.path:
    sys.path.insert(0, _MV_ROOT)

from dcc_blender.lighting import (  # noqa: E402,F401
    _bbox_center_height,
    _clear_lights,
    _place_lights,
    add_three_point,
    add_three_point_group,
    brighten_materials,
)

__all__ = ["add_three_point", "add_three_point_group", "brighten_materials"]

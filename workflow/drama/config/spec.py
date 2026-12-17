# -*- coding: utf-8 -*-
"""短剧交付规格单一事实源（对齐开源影视流程 config/spec.py）。

值与参考项目 SPEC 保持一致（30fps / 4K / AgX / METRIC）；帧范围按短剧
逐镜装配另定（drama_master 默认 0~300，produce 链按 plan 覆写）。
改动需同步 docs：drama/AGENTS.md 与 standards 对账见 qa/verify_docs。
"""
from __future__ import annotations

SPEC = {
    "fps": (30, 1.0),
    "res": (3840, 2160, 100),
    "unit": ("METRIC", 1.0),
    "view_transform": "AgX",
    "look": "None",
    "display_device": "sRGB",
    "file_format": "PNG",
    "color_mode": "RGBA",
    "frame_start": 0,
    "frame_end": 300,
}

# 命名前缀沿用参考项目短横线体系（CH-/SE-/LGHT-/CAM-/MUS-）
NAMING_PREFIXES = {
    "character": "CH-",
    "set": "SE-",
    "light": "LGHT-",
    "camera": "CAM-",
    "music": "MUS-",
}


def spec_tuple(key):
    value = SPEC[key]
    return tuple(value) if isinstance(value, list) else value

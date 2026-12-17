# -*- coding: utf-8 -*-
"""08 post 检查：合成输出总线（色彩管理 + 输出格式），对齐交付 SPEC。"""
import os
import sys

_HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import bpy  # noqa: E402

import common  # noqa: E402


def main():
    levels = []
    sc = bpy.context.scene
    for name, lv, detail in common.spec_check_scene(sc):
        if lv != "PASS":
            lv = "FAIL"
        levels.append(("post_" + name, lv, detail))
    common.finish("08_post", levels, {"mode": "check"}, suffix="check")


if __name__ == "__main__":
    main()

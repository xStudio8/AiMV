# -*- coding: utf-8 -*-
"""07 render 检查：渲染输出规格（格式/色彩模式/分辨率），对齐 config/spec.py。
"""
import os
import sys

_HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import bpy  # noqa: E402

import common  # noqa: E402
from config.spec import SPEC  # noqa: E402


def main():
    levels = []
    sc = bpy.context.scene
    r = sc.render
    ok_fmt = (r.image_settings.file_format == SPEC["file_format"]
              and r.image_settings.color_mode == SPEC["color_mode"])
    levels.append(("render_output",
                   "PASS" if ok_fmt else "FAIL",
                   "%s %s" % (r.image_settings.file_format,
                              r.image_settings.color_mode)))
    ok_res = (r.resolution_x, r.resolution_y) == tuple(SPEC["res"][:2])
    levels.append(("render_res", "PASS" if ok_res else "FAIL",
                   "%dx%d" % (r.resolution_x, r.resolution_y)))
    common.finish("07_render", levels, {"mode": "check"}, suffix="check")


if __name__ == "__main__":
    main()

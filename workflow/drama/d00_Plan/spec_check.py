# -*- coding: utf-8 -*-
"""01 spec 检查：交付规格基准（30fps/AgX/分辨率/单位/帧范围）。

用法（Blender 无头）:
  blender -b <目标.blend> -noaudio --python d00_Plan/spec_check.py
报告写 Saved/MV/Log/<YYYYMMDD>/，VERDICT= 行供 runner 解析。
"""
import os
import sys

_HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import bpy  # noqa: E402

import common  # noqa: E402


def check_scene(sc, out):
    """逐项对照 SPEC；就地追加 (name, level, detail)。"""
    out.extend(common.spec_check_scene(sc))
    return out


def main():
    levels = []
    scenes = [sc for sc in bpy.data.scenes if sc is not None]
    if not scenes:
        levels.append(("scenes", "FAIL", "无场景"))
    else:
        for sc in scenes:
            sub = []
            check_scene(sc, sub)
            levels.extend(("scene:%s_%s" % (sc.name, n), lv, d) for n, lv, d in sub)
    common.finish("01_spec", levels, {"mode": "check"}, suffix="check")


if __name__ == "__main__":
    main()

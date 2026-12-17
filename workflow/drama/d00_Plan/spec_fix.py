# -*- coding: utf-8 -*-
"""01 spec 修复：把 SPEC 幂等写入场景，内存内复测后出报告。

用法（Blender 无头）:
  blender -b <目标.blend> -noaudio --python d00_Plan/spec_fix.py
"""
import os
import sys

_HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import bpy  # noqa: E402

import common  # noqa: E402


def main():
    levels = []
    scenes = [sc for sc in bpy.data.scenes if sc is not None]
    if not scenes:
        levels.append(("scenes", "FAIL", "无场景"))
    else:
        for sc in scenes:
            changes = common.apply_spec(sc)
            levels.append(("scene:%s_applied" % sc.name, "PASS",
                           "changed=%d" % len(changes or {})))
        # 内存内复测：fix 后必须 PASS，否则 fix 报告 FAIL（闭环生效）
        for sc in scenes:
            out = common.revalidate(common.spec_check_scene, [sc],
                                    prefix="scene:%s" % sc.name)
            levels.extend(("scene:%s_recheck" % sc.name, lv, d)
                          for _n, lv, d in [(x[0], x[1], x[2]) for x in out])
    common.finish("01_spec", levels, {"mode": "fix"}, suffix="fix")


if __name__ == "__main__":
    main()

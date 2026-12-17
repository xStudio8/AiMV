# -*- coding: utf-8 -*-
"""05 camera 检查：相机与切镜。

规则：场景内至少 1 台相机（FAIL）；每镜一机位清单 INFO 记录；
相机有动画或约束（约束/动画都无且仅 1 台时 INFO）。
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
    cams = [o for o in bpy.data.objects if o.type == "CAMERA"]
    if not cams:
        levels.append(("camera_present", "FAIL", "场景内无相机"))
    else:
        levels.append(("camera_present", "PASS",
                       "%d 台: %s" % (len(cams), ", ".join(c.name for c in cams[:4]))))
    locked = [c.name for c in cams
              if c.constraints or (c.data and c.data.animation_data
                                   and c.data.animation_data.action)]
    levels.append(("camera_locked", "PASS" if locked else "INFO",
                   "%d 台已锁定（动画/约束），其余为人工切镜" % len(locked)))
    common.finish("05_camera", levels, {"mode": "check"}, suffix="check")


if __name__ == "__main__":
    main()

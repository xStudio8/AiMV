# -*- coding: utf-8 -*-
"""05 camera 修复：场景无相机时补一台 CAM-Coverage 兜底相机并锁定为当前视角。

存在相机时不做任何事（幂等）。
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
    if cams:
        levels.append(("camera_fix", "PASS", "已有 %d 台相机，无需修复" % len(cams)))
    else:
        cam_data = bpy.data.cameras.new("CAM-Coverage")
        cam = bpy.data.objects.new("CAM-Coverage", cam_data)
        bpy.context.collection.objects.link(cam)
        bpy.context.scene.camera = cam
        levels.append(("camera_fix", "PASS", "已补兜底相机 CAM-Coverage"))
    out = common.revalidate(
        lambda sc: [("camera_present", "PASS" if
                      any(o.type == "CAMERA" for o in sc.objects) else "FAIL", "")],
        [bpy.context.scene], prefix="camera_recheck")
    levels.extend(out)
    common.finish("05_camera", levels, {"mode": "fix"}, suffix="fix")


if __name__ == "__main__":
    main()

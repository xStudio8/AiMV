# -*- coding: utf-8 -*-
"""构建 drama master .blend：空场景 + SPEC 幂等写入，存 Assets/mv/pro/drama_master.blend。

用法（Blender 无头）:
  blender --factory-startup -b -noaudio --python drama/build_master.py
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import bpy  # noqa: E402

import common  # noqa: E402


def main():
    # 清理出厂默认对象（Cube/Camera/Light），避免 role_naming 误报缺前缀
    for obj in list(bpy.data.objects):
        if obj.name in ("Cube", "Camera", "Light"):
            bpy.data.objects.remove(obj, do_unlink=True)
    sc = bpy.context.scene or bpy.data.scenes.new("drama_master")
    # 兜底相机（CAM- 前缀，对齐 camera_fix 语义）：master 无相机时 camera_check FAIL
    if not any(o.type == "CAMERA" for o in bpy.data.objects):
        cam_data = bpy.data.cameras.new("CAM-Coverage")
        cam = bpy.data.objects.new("CAM-Coverage", cam_data)
        sc.collection.objects.link(cam)
        sc.camera = cam
    changes = common.apply_spec(sc)
    root = common.repo_root()
    if root is None:
        common.log("无法定位工程根，不落盘")
        sys.exit(1)
    out = os.path.join(root, "Assets", "mv", "pro", "drama_master.blend")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=out)
    common.log("master=%s changes=%d" % (out, len(changes or {})))
    print("VERDICT=PASS")


if __name__ == "__main__":
    main()

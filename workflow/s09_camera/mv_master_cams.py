# -*- coding: utf-8 -*-
"""MV_Master 序列级多机位编排：4 机位样张 + 导播计划（5.3 无头）。

机位体系参照 UE 侧 MV_Stage（Wide 24/Close 50/Side 35/High 35）。
坑位（已验证）：EEVEE 黑帧 CYCLES 回退三灯×1.8；filepath 无 # 自拼帧号；
Render Result 不可靠从落盘 PNG 读；角色面朝 -Y 正面相机在 -Y 侧；
mathutils.Vector 单次调用；import math/sys 别忘；cs_*/WGT- 过滤。
用法：blender5.3 -b --factory-startup --python mv_master_cams.py
"""
import bpy
import json
import math
import mathutils
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from three_point_light import add_three_point, brighten_materials  # noqa: E402

MOTION = r"D:\Assets\mv\workflow\04_Anim\CH_SK_Natasha_Baseball_Idle_motion.blend"
OUT_DIR = r"D:\Assets\mv\workflow\06_Light\renders\master_cams"
FRAME = 19


def log(m):
    print("[MC] %s" % m, flush=True)


def read_maxlum(fp):
    img = bpy.data.images.load(fp)
    px = list(img.pixels)
    step = 4 * max(1, (img.size[0] * img.size[1]) // 5000)
    smp = px[0:len(px):step]
    lum = sorted(0.299 * smp[j] + 0.587 * smp[j + 1] + 0.114 * smp[j + 2]
                 for j in range(0, len(smp) - 3, 4))
    v = lum[-1] * 255 if lum else 0.0
    bpy.data.images.remove(img)
    return v


def render_cam(sc, cam, name):
    """渲单机位样张（EEVEE 黑帧 CYCLES 回退），返回 (fp, maxLum)。"""
    sc.camera = cam
    fp = os.path.join(OUT_DIR, "%s.png" % name)
    sc.render.engine = "BLENDER_EEVEE"
    sc.render.filepath = fp
    sc.render.image_settings.file_format = "PNG"
    bpy.ops.render.render(write_still=True)
    v = read_maxlum(fp)
    if v < 10:  # 黑帧回退：CYCLES + 三灯提亮（一次性）
        sc.render.engine = "CYCLES"
        sc.cycles.samples = 32
        for n in ("LGHT_Key", "LGHT_Fill", "LGHT_Rim"):
            o = bpy.data.objects.get(n)
            if o and o.data:
                o.data.energy *= 1.8
        sc.render.filepath = fp
        bpy.ops.render.render(write_still=True)
        v = read_maxlum(fp)
    return fp, v


def main():
    if not os.path.isfile(MOTION):
        log("FAIL 缺少 motion 产物: %s" % MOTION)
        sys.exit(1)
    os.makedirs(OUT_DIR, exist_ok=True)
    bpy.ops.wm.open_mainfile(filepath=MOTION)
    sc = bpy.context.scene
    sc.frame_set(FRAME)
    mesh = next((o for o in bpy.data.objects if o.type == "MESH"
                 and "Body" in o.name
                 and not o.name.startswith(("cs_", "WGT-"))), None)
    if mesh is None:
        log("FAIL 未找到角色 Body 网格")
        sys.exit(1)
    add_three_point(sc, mesh)
    brighten_materials()
    mw = mathutils.Vector
    bb = [mesh.matrix_world @ mw(c) for c in mesh.bound_box]
    cx = (min(b.x for b in bb) + max(b.x for b in bb)) / 2
    cy = (min(b.y for b in bb) + max(b.y for b in bb)) / 2
    cz = (min(b.z for b in bb) + max(b.z for b in bb)) / 2
    h = max(max(b.z for b in bb) - min(b.z for b in bb), 1.0)
    bpy.context.view_layer.update()

    # 4 机位（Wide 24 正面全身 / Close 50 面部 / Side 35 侧面 / High 35 高俯）
    cams = []
    cam_specs = [
        ("CAM_Wide", 24.0, (cx, cy - h * 3.0, cz + h * 0.15),
         (math.pi / 2, 0, 0)),
        ("CAM_Close", 50.0, (cx, cy - h * 1.2, cz + h * 0.32),
         (math.pi / 2, 0, 0)),
        ("CAM_Side", 35.0, (cx + h * 2.2, cy, cz + h * 0.15),
         (math.pi / 2, 0, math.pi / 2)),
        ("CAM_High", 35.0, (cx, cy - h * 2.0, cz + h * 1.6),
         (1.1, 0, 0)),
    ]
    for name, lens, loc, rot in cam_specs:
        cd = bpy.data.cameras.new(name)
        cd.lens = lens
        o = bpy.data.objects.new(name, cd)
        o.location = loc
        o.rotation_euler = rot
        sc.collection.objects.link(o)
        cams.append((name, o))

    results = {}
    for name, cam in cams:
        fp, v = render_cam(sc, cam, name.replace("CAM_", "").lower())
        results[name] = "ok" if v >= 10 else "fail"
        log("%s maxLum=%.0f %s" % (name, v, results[name]))

    # 导播计划（JSON）：4 段各 9 帧轮切机位
    plan = {"fps": 30, "total_frames": 37, "shots": [
        {"shot": i + 1, "camera": cams[i % 4][0],
         "frame_start": 1 + i * 9, "frame_end": min(37, 9 + i * 9)}
        for i in range(4)]}
    plan_fp = os.path.join(OUT_DIR, "shot_plan.json")
    with open(plan_fp, "w", encoding="utf-8") as f:
        json.dump(plan, f, ensure_ascii=False, indent=2)
    log("PLAN %s" % plan_fp)

    ok = all(v == "ok" for v in results.values())
    log("SUMMARY " + " ".join(
        "%s=%s" % (k.replace("CAM_", "").lower(), v)
        for k, v in results.items()) + " plan=saved")
    sys.exit(0 if ok else 1)


main()

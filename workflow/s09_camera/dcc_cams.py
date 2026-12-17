# -*- coding: utf-8 -*-
r"""机位精调（规范阶段：节拍同步与 FX）——切镜吸附节拍 + 朝向校验。
（原 blender/pipeline/cams.py）

blender5.3 -b --factory-startup --python workflow/s09_camera/dcc_cams.py -- --shot <i>
主循环：python workflow/s09_camera/dcc_cams.py（subprocess 段隔离）
"""
import bpy
import json
import math
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_MV_ROOT = _HERE
for _ in range(4):
    if os.path.isfile(os.path.join(_MV_ROOT, "mv_dcc_core.py")):
        break
    _MV_ROOT = os.path.dirname(_MV_ROOT)
sys.path.insert(0, _MV_ROOT)
import mv_dcc_core as core  # noqa: E402

SHOTS = core.SHOTS


def look_at(o, target):
    d = target - o.location
    if d.length < 1e-6:
        return False
    rot = d.to_track_quat("-Z", "Y").to_euler()
    diff = max(abs(rot.x - o.rotation_euler.x) % (2 * math.pi),
               abs(rot.y - o.rotation_euler.y) % (2 * math.pi),
               abs(rot.z - o.rotation_euler.z) % (2 * math.pi))
    if min(diff, 2 * math.pi - diff) > math.radians(30):
        o.rotation_euler = rot
        return True
    return False


def refine_shot(shot, beat_frames):
    import bpy
    import mathutils
    sid = shot["shot_id"]
    fp = os.path.join(SHOTS, sid, sid + ".blend")
    if not os.path.isfile(fp):
        core.log("RC", "%s FAIL 段工程不存在" % sid)
        return None
    core.backup_bak(fp, "cams")
    bpy.ops.wm.open_mainfile(filepath=fp)
    sc = bpy.context.scene
    snaps = warns = lookfix = 0
    for cut in shot["cuts"]:
        near = min(beat_frames, key=lambda b: abs(b - cut["frame"]))
        if abs(near - cut["frame"]) < 8 and near != cut["frame"]:
            cut["frame"] = near
            snaps += 1
        elif near != cut["frame"]:
            warns += 1
    body = next((o for o in sc.objects if o.type == "MESH"
                 and "CH_SK" in o.name and "Body" in o.name), None)
    target = None
    if body:
        import mathutils
        mw = mathutils.Vector
        bb = [body.matrix_world @ mw(c) for c in body.bound_box]
        target = mw((sum(b[i] for b in bb) / 8
                     for i in range(3))) if False else None
        target = mw(((min(b.x for b in bb) + max(b.x for b in bb)) / 2,
                     (min(b.y for b in bb) + max(b.y for b in bb)) / 2,
                     (min(b.z for b in bb) + max(b.z for b in bb)) / 2))
    for cut in shot["cuts"]:
        cam = sc.objects.get(cut["camera"])
        if cam is None:
            continue  # P1-6：缺相机 cut SKIP
        if target is not None and look_at(cam, target):
            lookfix += 1
        for m in sc.timeline_markers:
            if m.name == cut["camera"]:
                m.frame = cut["frame"]
    bpy.ops.wm.save_as_mainfile(filepath=fp, compress=True)
    core.log("RC", "%s snaps=%d warns=%d lookfix=%d"
             % (sid, snaps, warns, lookfix))
    return snaps, warns, lookfix


def main_loop():
    plan = core.load_plan()
    bf = [b["frame"] for b in json.load(open(
        core.BD.replace("shots_breakdown.json",
                        "04_Anim/beat_plan.json"),
        encoding="utf-8"))["beats"]]
    for shot in plan["shots"]:
        refine_shot(shot, bf)


if __name__ == "__main__":
    if "--shot" in sys.argv:
        i = int(sys.argv[sys.argv.index("--shot") + 1])
        plan = core.load_plan()
        bf = [b["frame"] for b in json.load(open(
            core.BD.replace("shots_breakdown.json",
                            "04_Anim/beat_plan.json"),
            encoding="utf-8"))["beats"]]
        refine_shot(plan["shots"][i], bf)
    else:
        main_loop()

# -*- coding: utf-8 -*-
r"""蒙皮终修（规范阶段：表演与动画→质量控制）——蒙皮指向收敛。
（原 blender/pipeline/bindings.py）

blender5.3 -b --factory-startup --python workflow/s03_rig/dcc_bindings.py -- --shot <i>
主循环：python workflow/s03_rig/dcc_bindings.py（subprocess 段隔离）
"""
import bpy
import json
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


def fix_shot(shot):
    import bpy
    sid = shot["shot_id"]
    fp = os.path.join(SHOTS, sid, sid + ".blend")
    if not os.path.isfile(fp):
        core.log("FB", "%s FAIL 段工程缺失" % sid)
        return False
    core.backup_bak(fp, "bind")
    bpy.ops.wm.open_mainfile(filepath=fp)
    sc = bpy.context.scene
    body = next((o for o in sc.objects if o.type == "MESH"
                 and "CH_SK" in o.name and "Body" in o.name), None)
    if body is None:
        core.log("FB", "%s FAIL 无 Body" % sid)
        return False
    mod = next((m for m in body.modifiers if m.type == "ARMATURE"), None)
    if mod is None:
        core.log("FB", "%s FAIL 无 armature modifier" % sid)
        return False
    # 蒙皮指向本地 ARP rig（link→本地）
    if mod.object and mod.object.library is not None:
        tgt = mod.object.name.split(".")[0]
        local = next((o for o in sc.objects if o.type == "ARMATURE"
                      and o.library is None
                      and o.name.split(".")[0] == tgt
                      and any(b.name.startswith("c_")
                              for b in o.data.bones)), None)
        if local is None:
            mod.object.data.make_local()
            local = mod.object.make_local() or mod.object
        mod.object = local
        core.log("FB", "%s 蒙皮重绑 → %s" % (sid, local.name))
    # 清 link 冗余骨架副本（与本地 rig 同名 link 版）
    removed = 0
    for old in [o for o in list(sc.objects)
                if o.type == "ARMATURE" and o.library is not None
                and o.name.split(".")[0] == "rig"]:
        try:
            sc.objects.unlink(old)
            removed += 1
        except Exception:
            pass
    arm = mod.object
    ad = arm.animation_data
    alive = False
    pb = next((p for p in arm.pose.bones
               if p.name.startswith("c_")), None)
    if pb:
        f0 = shot["frame_start"]
        sc.frame_set(f0)
        bpy.context.view_layer.update()
        p1 = tuple(round(v, 3) for v in pb.matrix.to_translation())
        sc.frame_set(f0 + 150)
        bpy.context.view_layer.update()
        p2 = tuple(round(v, 3) for v in pb.matrix.to_translation())
        alive = p1 != p2
    bpy.ops.wm.save_as_mainfile(filepath=fp, compress=True)
    core.log("FB", "%s removed=%d alive=%s" % (sid, removed, alive))
    return alive


def main_loop():
    plan = core.load_plan()
    ok = 0
    for shot in plan["shots"]:
        if fix_shot(shot):
            ok += 1
    core.log("FB", "SUMMARY alive=%d/%d" % (ok, len(plan["shots"])))


if __name__ == "__main__":
    if "--shot" in sys.argv:
        i = int(sys.argv[sys.argv.index("--shot") + 1])
        plan = core.load_plan()
        fix_shot(plan["shots"][i])
    else:
        main_loop()

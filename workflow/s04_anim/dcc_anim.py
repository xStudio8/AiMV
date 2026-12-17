# -*- coding: utf-8 -*-
r"""表演装配（规范阶段：表演与动画）——单/双角色参数化 NLA。
（原 blender/pipeline/anim.py）

blender5.3 -b --factory-startup --python workflow/s04_anim/dcc_anim.py -- --shot <i>
主循环：python workflow/s04_anim/dcc_anim.py（core.run_per_shot 段隔离）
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

DUAL = os.environ.get("DUAL") == "1"  # 双角色开关


def build_anim(shot):
    sid = shot["shot_id"]
    sdir = os.path.join(SHOTS, sid)
    fp = os.path.join(sdir, sid + ".blend")
    if not os.path.isfile(fp):
        core.log("AN2", "%s FAIL 段工程不存在" % sid)
        return False
    core.backup_bak(fp, "anim")
    bpy.ops.wm.open_mainfile(filepath=fp)
    sc = bpy.context.scene
    # ARP c_* 过滤（双角色场景防选 Rigify 636 骨）
    arm = max((o for o in sc.objects if o.type == "ARMATURE"
               and o.library is None
               and any(b.name.startswith("c_") for b in o.data.bones)),
              key=lambda o: len(o.data.bones), default=None)
    if arm is None:
        core.log("AN2", "%s FAIL 无本地 ARP rig" % sid)
        return False
    act_name = core.pick_action(shot.get("energy", 5))
    src = os.path.join(core.ANIM_DIR, act_name + ".blend")
    if not os.path.isfile(src):
        core.log("AN2", "%s FAIL 动作缺 %s" % (sid, act_name))
        return False
    with bpy.data.libraries.load(src, link=False) as (df, dt):
        dt.actions = [act_name]
    if not dt.actions:
        core.log("AN2", "%s FAIL 动作库无 %s" % (sid, act_name))
        return False
    act = dt.actions[0]
    ad = arm.animation_data or arm.animation_data_create()
    ad.action = act  # 直接挂载（P1-4：不再叠加 NLA strip 双采样）
    sc.frame_set(shot["frame_start"])
    out = fp
    bpy.ops.wm.save_as_mainfile(filepath=out, compress=True)
    core.log("AN2", "%s action=%s frames=%d-%d saved"
             % (sid, act_name, shot["frame_start"], shot["frame_end"]))
    return True


def main_loop():
    plan = core.load_plan()
    ok = 0
    for i, shot in enumerate(plan["shots"]):
        if build_anim(shot):
            ok += 1
    core.log("AN2", "SUMMARY built=%d/%d" % (ok, len(plan["shots"])))


if __name__ == "__main__":
    if "--shot" in sys.argv:
        i = int(sys.argv[sys.argv.index("--shot") + 1])
        plan = core.load_plan()
        build_anim(plan["shots"][i])
    else:
        main_loop()

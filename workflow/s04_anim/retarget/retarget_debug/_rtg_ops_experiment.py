# -*- coding: utf-8 -*-
"""验证实验: 给 RTG 补 op 栈 + 显式链映射后, 重定向产物是否有真实骨骼运动。

只写: RTG_Manny_To_MMD_Standard 配置 + 试验产物 /Game/Characters/Motions/_RTG_Probe
"""
# 目录重组: 自动上溯定位 MV 根(含 mv_log.py), 与脚本所在层级无关
import os as _os, sys as _sys
_p = _os.path.dirname(_os.path.abspath(__file__))
while _p and not _os.path.isfile(_os.path.join(_p, 'mv_log.py')):
    _q = _os.path.dirname(_p)
    if _q == _p:
        break
    _p = _q
if _p and _p not in _sys.path:
    _sys.path.insert(0, _p)

import unreal

from mv_log import write_report

AL = unreal.AnimationLibrary
L = []


def p(s):
    L.append(str(s))


MANNY_MESH = "/Game/Characters/Mannequins/Meshes/SKM_Manny"
STD_MESH = "/Game/Characters/Rig/MMD/MMD_Standard_Mesh"
RTG = "/Game/Characters/Rig/MMD/RTG_Manny_To_MMD_Standard"
SRC_ANIM = "/Game/Animations/GASP/Animations/Walk/M_Neutral_Walk_Loop_F"
PROBE_ROOT = "/Game/Characters/Motions/_RTG_Probe"
CHAINS = ("Spine", "Head", "LeftArm", "RightArm", "LeftLeg", "RightLeg")


def motion_count(a):
    names = list(AL.get_animation_track_names(a))
    moving = 0
    for n in names:
        vals = []
        for t in (0.0, 0.7, 1.4, 2.1, 2.8):
            try:
                tr = AL.get_bone_pose_for_time(a, n, t, False)
                r = tr.get_editor_property("rotation")
                v = tr.get_editor_property("translation")
                vals.append((r.x, r.y, r.z, r.w, v.x, v.y, v.z))
            except Exception:
                break
        if len(vals) == 5 and max(
                max(abs(x[k] - vals[0][k]) for k in range(7)) for x in vals[1:]) > 0.001:
            moving += 1
    return len(names), moving


rtg = unreal.load_asset(RTG)
c = unreal.IKRetargeterController.get_controller(rtg)
p("before ops=%d" % c.get_num_retarget_ops())
if c.get_num_retarget_ops() == 0:
    try:
        c.add_default_ops()
        p("add_default_ops -> %d" % c.get_num_retarget_ops())
    except Exception as ex:
        p("add_default_ops EXC %r" % ex)
for i in range(c.get_num_retarget_ops()):
    p("  op[%d]=%s" % (i, c.get_op_name(i)))
for n in CHAINS:
    for op in (["None"] + [str(c.get_op_name(i)) for i in range(c.get_num_retarget_ops())]):
        try:
            ok = c.set_source_chain(n, n, unreal.Name(op))
            if ok:
                p("mapped %-9s op=%s" % (n, op))
                break
        except Exception:
            pass
    else:
        p("WARN cannot map %s" % n)
for n in CHAINS:
    p("  verify %-9s -> %r" % (n, c.get_source_chain(n)))
unreal.EditorAssetLibrary.save_asset(RTG, only_if_is_dirty=False)

unreal.EditorAssetLibrary.make_directory(PROBE_ROOT)
ar = unreal.AssetRegistryHelpers.get_asset_registry()
inp = unreal.IKRetargetBatchOperationInputs()
d = ar.get_asset_by_object_path("%s.%s" % (SRC_ANIM, SRC_ANIM.rsplit("/", 1)[-1]))
p("asset_data valid=%s" % (d.is_valid() if d else False))
inp.assets_to_retarget = [d]
inp.source_mesh = unreal.load_asset(MANNY_MESH)
inp.target_mesh = unreal.load_asset(STD_MESH)
inp.ik_retarget_asset = rtg
inp.target_path = PROBE_ROOT
try:
    res = unreal.IKRetargetBatchOperation.run_batch_retarget(inp)
    p("retarget results=%d" % len(res))
    for r in res:
        p("  result=%s" % r)
except Exception as ex:
    p("retarget EXC %r" % ex)
unreal.EditorAssetLibrary.save_directory(PROBE_ROOT, True)

p("=" * 60)
p("source GASP: %s" % (motion_count(unreal.load_asset(SRC_ANIM)),))
p("old Retargeted_GASP: %s" % (
    motion_count(unreal.load_asset(
        "/Game/Characters/Motions/Retargeted_GASP/M_Neutral_Walk_Loop_F")),))
for f in unreal.EditorAssetLibrary.list_assets(PROBE_ROOT, False, False):
    p("new %s: %s" % (f, motion_count(unreal.load_asset(f))))
write_report("_rtg_ops_experiment_result.txt", "\n".join(L))

# -*- coding: utf-8 -*-
"""只读验收: CONFIG_MMD 链路(新模型 + 离线重定向动画)是否真的可用。"""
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


CHAR = "/Game/Characters/NPR/FBX/lanruo_Apose/lanruo_Apose"
ANIM = "/Game/Characters/Motions/Retargeted_GASP_To_FBX/M_Neutral_Walk_Loop_F"
STD_ANIM = "/Game/Characters/Motions/Retargeted_GASP/M_Neutral_Walk_Loop_F"
IKR = "/Game/Characters/Rig/MMD/IKR_FBX_lanruo_Apose"
RTG1 = "/Game/Characters/Rig/MMD/RTG_Manny_To_MMD_Standard"
RTG2 = "/Game/Characters/Rig/MMD/RTG_Standard_To_FBX_lanruo_Apose"


def motion(a):
    names = list(AL.get_animation_track_names(a))
    moving = 0
    for n in names:
        vals = []
        for t in (0.0, 0.7, 1.4, 2.1):
            try:
                tr = AL.get_bone_pose_for_time(a, n, t, False)
                r, v = tr.get_editor_property("rotation"), tr.get_editor_property("translation")
                vals.append((r.x, r.y, r.z, r.w, v.x, v.y, v.z))
            except Exception:
                break
        if len(vals) == 4 and max(
                max(abs(x[k] - vals[0][k]) for k in range(7)) for x in vals[1:]) > 0.001:
            moving += 1
    return len(names), moving


mesh = unreal.load_asset(CHAR)
anim = unreal.load_asset(ANIM)
p("CHAR exists=%s ANIM exists=%s" % (bool(mesh), bool(anim)))
if mesh and anim:
    ms = mesh.get_editor_property("skeleton").get_path_name()
    as_ = anim.get_editor_property("skeleton").get_path_name()
    p("mesh skeleton = %s" % ms)
    p("anim skeleton = %s" % as_)
    p("SKELETON MATCH = %s" % (ms == as_))
    p("anim motion tracks=%d moving=%d" % motion(anim))
std = unreal.load_asset(STD_ANIM)
if std:
    p("standard-layer motion tracks=%d moving=%d" % motion(std))

ikr = unreal.load_asset(IKR)
if ikr:
    c = unreal.IKRigController.get_controller(ikr)
    chains = [str(x.get_editor_property("chain_name")) for x in c.get_retarget_chains()]
    p("target IKRig chains(%d) = %s" % (len(chains), chains))
for path in (RTG1, RTG2):
    r = unreal.load_asset(path)
    if not r:
        p("%s MISSING" % path)
        continue
    c = unreal.IKRetargeterController.get_controller(r)
    names = ("Spine", "Head", "LeftArm", "RightArm", "LeftLeg", "RightLeg")
    bad = [n for n in names if str(c.get_source_chain(n)) != n]
    p("%s ops=%d bad_mappings=%s" % (
        path.rsplit("/", 1)[-1], c.get_num_retarget_ops(), bad))
write_report("_final_chain_verify_result.txt", "\n".join(L))

# -*- coding: utf-8 -*-
"""只读: 确认 1879 支 Retargeted_GASP 里是否真的有骨骼运动。"""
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


for m in ("get_bone_pose_for_time", "get_bone_poses_for_frame",
          "get_transformation_keys", "get_raw_track_position_data"):
    f = getattr(AL, m, None)
    p("%s doc=%s" % (m, (f.__doc__ or "")[:340].replace("\n", " ")))

CASES = [
    ("/Game/Animations/GASP/Animations/Walk/M_Neutral_Walk_Loop_F",
     ["thigh_l", "calf_l", "upperarm_l", "spine_03"]),
    ("/Game/Characters/Motions/Retargeted_GASP/M_Neutral_Walk_Loop_F",
     ["左足", "左ひざ", "左腕", "上半身"]),
    ("/Game/Characters/Motions/Retargeted_GASP_To_FBX/M_Neutral_Walk_Loop_F",
     ["足_l", "ひざ_l", "腕_l", "上半身"]),
    ("/Game/Characters/Motions/Retargeted_GASP/LookAtPOI_test_crouch_loop",
     ["左足", "左ひざ", "左腕", "上半身"]),
]

for path, bones in CASES:
    a = unreal.load_asset(path)
    p("=" * 60)
    p("%s -> %s" % (path, bool(a)))
    if not a:
        continue
    for b in bones:
        nb = unreal.Name(b)
        vals = []
        for fr in (0, 15, 30, 45, 60):
            try:
                t = AL.get_bone_pose_for_time(a, nb, fr / 30.0, False)
                r = t.get_editor_property("rotation")
                vals.append("(%.3f,%.3f,%.3f,%.3f)" % (r.x, r.y, r.z, r.w))
            except Exception as ex:
                vals.append("ERR:%s" % str(ex)[:60])
        p("  %-12s %s" % (b, " ".join(vals)))
    try:
        ks = AL.get_transformation_keys(a, unreal.Name(bones[0]))
        p("  transformation_keys(%s)=%d sample=%s" % (bones[0], len(ks), str(ks[:2])[:200]))
    except Exception as ex:
        p("  transformation_keys ERR %r" % ex)
    try:
        ap = a.get_anim_pose_at_frame(30)
        p("  get_anim_pose_at_frame(30) -> %s" % str(ap)[:200])
    except Exception as ex:
        p("  get_anim_pose_at_frame ERR %r" % ex)

write_report("_pose_verify_probe_result.txt", "\n".join(L))

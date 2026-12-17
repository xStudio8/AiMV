# -*- coding: utf-8 -*-
"""只读: 用动画轨道里的 Name 对象直接取姿态, 排除非 ASCII 骨名编码干扰。"""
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


CASES = [
    ("/Game/Animations/GASP/Animations/Walk/M_Neutral_Walk_Loop_F", ["thigh_l", "upperarm_l"]),
    ("/Game/Characters/Motions/Retargeted_GASP/M_Neutral_Walk_Loop_F", ["左足", "左腕", "センター"]),
    ("/Game/Characters/Motions/Retargeted_GASP_To_FBX/M_Neutral_Walk_Loop_F", ["足_l", "腕_l", "センター"]),
    ("/Game/Characters/NPR/FBX/lanruo_Apose/侠客行-all_bone_anim", ["足_l", "腕_l", "センター"]),
]

for path, want in CASES:
    a = unreal.load_asset(path)
    p("=" * 60)
    p("%s -> %s" % (path, bool(a)))
    if not a:
        continue
    names = list(AL.get_animation_track_names(a))
    for w in want:
        n = next((x for x in names if str(x) == w), None)
        if n is None:
            p("  %-12s NOT IN TRACKS" % w)
            continue
        vals = []
        for t in (0.0, 0.5, 1.0, 1.5, 2.0):
            try:
                r = AL.get_bone_pose_for_time(a, n, t, False).get_editor_property("rotation")
                vals.append("(%.3f,%.3f,%.3f,%.3f)" % (r.x, r.y, r.z, r.w))
            except Exception as ex:
                vals.append("ERR:%s" % str(ex)[:50])
        p("  %-12s %s" % (w, " ".join(vals)))
        try:
            ps = AL.get_bone_poses_for_frame(a, [n], 30, False)
            r = ps[0].get_editor_property("rotation")
            p("    frame30 batch=(%.3f,%.3f,%.3f,%.3f)" % (r.x, r.y, r.z, r.w))
        except Exception as ex:
            p("    frame30 batch ERR %r" % ex)

write_report("_pose_final_probe_result.txt", "\n".join(L))

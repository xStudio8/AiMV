# -*- coding: utf-8 -*-
"""只读: 统计每个动画里"帧间姿态有变化"的骨骼轨道数量。"""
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
    "/Game/Animations/GASP/Animations/Walk/M_Neutral_Walk_Loop_F",
    "/Game/Characters/Motions/Retargeted_GASP/M_Neutral_Walk_Loop_F",
    "/Game/Characters/Motions/Retargeted_GASP/LookAtPOI_test_crouch_loop",
    "/Game/Characters/Motions/Retargeted_GASP_To_FBX/M_Neutral_Walk_Loop_F",
    "/Game/Characters/NPR/FBX/lanruo_Apose/侠客行-all_bone_anim",
]
TIMES = (0.0, 0.7, 1.4, 2.1, 2.8)

for path in CASES:
    a = unreal.load_asset(path)
    p("=" * 60)
    p("%s -> %s" % (path, bool(a)))
    if not a:
        continue
    names = list(AL.get_animation_track_names(a))
    moving = []
    for n in names:
        vals = []
        for t in TIMES:
            try:
                tr = AL.get_bone_pose_for_time(a, n, t, False)
                r = tr.get_editor_property("rotation")
                v = tr.get_editor_property("translation")
                vals.append((r.x, r.y, r.z, r.w, v.x, v.y, v.z))
            except Exception:
                break
        if len(vals) != len(TIMES):
            continue
        span = max(max(abs(x[k] - vals[0][k]) for k in range(7)) for x in vals[1:])
        if span > 0.001:
            moving.append((str(n), span))
    p("  tracks=%d moving_tracks=%d" % (len(names), len(moving)))
    p("  top10=%s" % sorted(moving, key=lambda x: -x[1])[:10])

write_report("_motion_scan_probe_result.txt", "\n".join(L))

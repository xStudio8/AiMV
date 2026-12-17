# -*- coding: utf-8 -*-
"""只读: 直接用 API 返回的 Name 对象查原始关键帧, 绕开非 ASCII 骨名编码问题。"""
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
    "/Game/Characters/Motions/Retargeted_GASP_To_FBX/M_Neutral_Walk_Loop_F",
    "/Game/Characters/NPR/FBX/lanruo_Apose/侠客行-all_bone_anim",
]

for path in CASES:
    a = unreal.load_asset(path)
    p("=" * 60)
    p("%s -> %s" % (path, bool(a)))
    if not a:
        continue
    names = list(AL.get_animation_track_names(a))
    p("  tracks=%d" % len(names))
    total_r = total_p = 0
    for n in names:
        try:
            total_r += len(AL.get_raw_track_rotation_data(a, n))
        except Exception:
            pass
        try:
            total_p += len(AL.get_raw_track_position_data(a, n))
        except Exception:
            pass
    p("  total raw rotation keys=%d  position keys=%d" % (total_r, total_p))
    want = ("thigh_l", "左足", "足_l", "センター")
    for n in names:
        sn = str(n)
        if sn not in want:
            continue
        try:
            q = AL.get_raw_track_rotation_data(a, n)
            head = ["(%.3f,%.3f,%.3f,%.3f)" % (v.x, v.y, v.z, v.w) for v in q[:4]]
            p("  %-12s rot_keys=%-4d %s" % (sn, len(q), " ".join(head)))
        except Exception as ex:
            p("  %-12s ERR %r" % (sn, ex))
    p("  first5=%s" % [str(x) for x in names[:5]])

write_report("_raw_keys_probe2_result.txt", "\n".join(L))

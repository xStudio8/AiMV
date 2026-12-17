# -*- coding: utf-8 -*-
"""只读: 用 get_raw_track_rotation_data 直接读关键帧, 判断动画是否真的有骨骼运动。"""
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
    ("/Game/Animations/GASP/Animations/Walk/M_Neutral_Walk_Loop_F",
     ["thigh_l", "calf_l", "upperarm_l", "lowerarm_l", "spine_03"]),
    ("/Game/Characters/Motions/Retargeted_GASP/M_Neutral_Walk_Loop_F",
     ["左足", "左ひざ", "左腕", "左ひじ", "上半身"]),
    ("/Game/Characters/Motions/Retargeted_GASP_To_FBX/M_Neutral_Walk_Loop_F",
     ["足_l", "ひざ_l", "腕_l", "ひじ_l", "上半身"]),
]

for path, bones in CASES:
    a = unreal.load_asset(path)
    p("=" * 60)
    p("%s -> %s" % (path, bool(a)))
    if not a:
        continue
    try:
        p("  get_num_keys=%s get_num_frames=%s" % (AL.get_num_keys(a), AL.get_num_frames(a)))
    except Exception as ex:
        p("  num_keys ERR %r" % ex)
    names = [str(x) for x in AL.get_animation_track_names(a)]
    p("  tracks=%d" % len(names))
    for b in bones:
        try:
            q = AL.get_raw_track_rotation_data(a, b)
            uniq = []
            for v in q[:6]:
                uniq.append("(%.3f,%.3f,%.3f,%.3f)" % (v.x, v.y, v.z, v.w))
            p("  %-12s in_tracks=%-5s keys=%-4d first=%s" %
              (b, b in names, len(q), " ".join(uniq)))
        except Exception as ex:
            p("  %-12s ERR %r" % (b, ex))

write_report("_raw_keys_probe_result.txt", "\n".join(L))

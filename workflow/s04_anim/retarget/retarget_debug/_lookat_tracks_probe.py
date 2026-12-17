# -*- coding: utf-8 -*-
"""只读诊断: 对比问题动画 / 正常动画 / 源动画的骨骼轨道与曲线数量。"""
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

L = []


def p(s):
    L.append(str(s))


AL = unreal.AnimationLibrary
p("AnimationLibrary methods: " + ", ".join(
    x for x in dir(AL) if any(k in x.lower() for k in
                              ("track", "bone", "key", "pose", "transform", "curve", "num")))[:1600])

TARGETS = [
    "/Game/Characters/Motions/Retargeted_GASP/LookAtPOI_test_crouch_loop",
    "/Game/Characters/Motions/Retargeted_GASP/M_Neutral_Walk_Loop_F",
    "/Game/Characters/Motions/Retargeted_GASP_To_FBX/M_Neutral_Walk_Loop_F",
    "/Game/Animations/GASP/Animations/Walk/M_Neutral_Walk_Loop_F",
]

for path in TARGETS:
    a = unreal.load_asset(path)
    p("=" * 60)
    p("ASSET %s -> %s" % (path, a.get_class().get_name() if a else "MISSING"))
    if not a:
        continue
    for fn in ("get_animation_track_names", "get_num_animation_tracks",
               "get_animation_curve_names", "get_num_animation_curves",
               "get_animation_notify_track_names"):
        f = getattr(AL, fn, None)
        if not f:
            continue
        argsets = [(a,), (a, unreal.RawCurveTrackTypes.RCT_FLOAT)]
        for args in argsets:
            try:
                v = f(*args)
                n = len(v) if hasattr(v, "__len__") else v
                p("  %s -> %s (sample=%s)" % (
                    fn, n, str(list(v)[:6])[:200] if hasattr(v, "__iter__") else ""))
                break
            except Exception as e:
                p("  %s(%d args) ERR %s" % (fn, len(args), str(e)[:120]))

write_report("_lookat_tracks_probe_result.txt", "\n".join(L))

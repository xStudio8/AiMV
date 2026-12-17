# -*- coding: utf-8 -*-
"""只读诊断: 检查问题动画是否真的有骨骼运动数据(排除静止/空轨道)。"""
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
TARGETS = [
    "/Game/Characters/Motions/Retargeted_GASP/LookAtPOI_test_crouch_loop",
    "/Game/Characters/Motions/Retargeted_GASP/M_Neutral_Walk_Loop_F",
]
BONES = ["センター", "上半身", "左足", "右足", "首"]

for path in TARGETS:
    a = unreal.load_asset(path)
    p("=" * 60)
    p("ASSET %s" % path)
    if not a:
        p("  MISSING")
        continue
    for fn in ("get_num_frames", "get_num_keys"):
        f = getattr(AL, fn, None)
        if f:
            try:
                p("  %s = %s" % (fn, f(a)))
            except Exception as e:
                p("  %s ERR %s" % (fn, str(e)[:100]))
    for bone in BONES:
        try:
            f0 = AL.get_bone_pose_for_frame(a, bone, 0)
            f10 = AL.get_bone_pose_for_frame(a, bone, 10)
            changed = str(f0) != str(f10)
            p("  %s frame0=%s frame10=%s changed=%s" % (
                bone, str(f0)[:110], str(f10)[:110], changed))
        except Exception as e:
            p("  %s ERR %s" % (bone, str(e)[:110]))

write_report("_lookat_pose_probe_result.txt", "\n".join(L))

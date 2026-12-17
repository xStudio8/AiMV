# -*- coding: utf-8 -*-
"""只读: 检查源/目标重定向动画的四肢骨骼是否真的有帧间运动。"""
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


p("get_bone_pose_for_frame doc=%s" % (AL.get_bone_pose_for_frame.__doc__ or "")[:600])
p("get_raw_track_rotation_data doc=%s" % (AL.get_raw_track_rotation_data.__doc__ or "")[:400])
p("get_bone_poses_for_frame doc=%s" % (AL.get_bone_poses_for_frame.__doc__ or "")[:400])

CASES = [
    ("/Game/Animations/GASP/Animations/Walk/M_Neutral_Walk_Loop_F",
     ["thigh_l", "calf_l", "upperarm_l", "lowerarm_l", "spine_03"]),
    ("/Game/Characters/Motions/Retargeted_GASP/M_Neutral_Walk_Loop_F",
     ["左足", "左ひざ", "左腕", "左ひじ", "上半身"]),
    ("/Game/Characters/Motions/Retargeted_GASP_To_FBX/M_Neutral_Walk_Loop_F",
     ["足_l", "ひざ_l", "腕_l", "ひじ_l", "上半身"]),
]
FRAMES = (0, 10, 20, 30, 40)

for path, bones in CASES:
    a = unreal.load_asset(path)
    p("=" * 60)
    p("%s -> %s" % (path, bool(a)))
    if not a:
        continue
    p("  length=%s num_frames=%s" %
      (a.get_editor_property("sequence_length"), AL.get_num_frames(a)))
    for b in bones:
        vals = []
        for fr in FRAMES:
            for args in ((a, b, fr, False), (a, b, fr, False, False), (a, b, fr)):
                try:
                    t = AL.get_bone_pose_for_frame(*args)
                    r = t.get_editor_property("rotation")
                    vals.append("%s=(%.3f,%.3f,%.3f,%.3f)" %
                                (fr, r.x, r.y, r.z, r.w))
                    break
                except Exception as ex:
                    err = ex
            else:
                vals.append("%s=ERR(%s)" % (fr, str(ex)[:80]))
        p("  %-12s %s" % (b, " ".join(vals)))

write_report("_anim_motion_probe_result.txt", "\n".join(L))

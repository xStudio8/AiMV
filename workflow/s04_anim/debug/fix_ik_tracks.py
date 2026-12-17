# -*- coding: utf-8 -*-
"""
修复: 移除 侠客行 动画中静止的 MMD IK 骨骼轨
原因: 该 VMD 是 FK 驱动的舞蹈, 足IK/つま先IK/足ik親/操作中心 只有静止单帧;
      插件的 PMX Bone Solver 检测到 IK 骨骼曲线后启用腿部 IK, 把腿钉死在默认姿势,
      导致"只有上半身动, 脚不移动"。删除这些静止轨后 IK 不再启用, 腿部 FK 正常播放。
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

import io
import os

import unreal

from mv_log import report_path
OUT = report_path("fix_ik_result.txt")

lines = []


def flush():
    with io.open(OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def p(m):
    lines.append(str(m))
    flush()


def pose_static(anim, bone, times=(5.0, 30.0, 60.0, 100.0, 150.0, 200.0)):
    """骨骼姿态在这些时间点是否完全一致"""
    vals = []
    for t in times:
        try:
            tr = unreal.AnimationLibrary.get_bone_pose_for_time(anim, bone, t, True)
            r = tr.rotation
            loc = tr.translation
            vals.append((round(loc.x, 3), round(loc.y, 3), round(loc.z, 3),
                         round(r.x, 4), round(r.y, 4), round(r.z, 4), round(r.w, 4)))
        except Exception:
            return None  # 无数据/读取失败
    return len(set(vals)) <= 1


def fix_anim(path, candidates):
    anim = unreal.EditorAssetLibrary.load_asset(path)
    if not anim:
        p("%s LOAD FAILED" % path)
        return
    p("=== %s ===" % path)
    tracks = [str(t) for t in unreal.AnimationLibrary.get_animation_track_names(anim)]
    for bone in candidates:
        if bone not in tracks:
            p("'%s' 无此轨, 跳过" % bone)
            continue
        static = pose_static(anim, bone)
        if static is None:
            p("'%s' 读取失败, 保守起见不删" % bone)
            continue
        if not static:
            p("'%s' 有运动数据, 保留" % bone)
            continue
        try:
            # bIncludeChildren=False: 带子骨骼删除在该工程不生效
            unreal.AnimationLibrary.remove_bone_animation(anim, bone, False, True)
            p("'%s' 静止 -> 已删除该骨骼轨" % bone)
        except Exception as e:
            p("'%s' 删除失败: %s" % (bone, e))
    try:
        unreal.EditorAssetLibrary.save_asset(path, only_if_is_dirty=False)
        p("saved: %s" % path)
    except Exception as e:
        p("save fail: %s" % e)


# MMD IK 相关节骨: 全静止则删
CANDIDATES = [
    "操作中心", "左足ＩＫ", "右足ＩＫ", "左足ik親", "右足ik親",
    "左つま先ＩＫ", "右つま先ＩＫ",
    "左足ＩＫＬ", "右足ＩＫＲ",
]

fix_anim("/Game/MV/Motions/侠客行", CANDIDATES)
flush()
print("[FixIK] done")

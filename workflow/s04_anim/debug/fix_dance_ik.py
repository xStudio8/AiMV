# -*- coding: utf-8 -*-
"""补充: 对侠客行-all 与 侠客行 检查并删除全静止的 MMD IK 骨轨"""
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
OUT = report_path("fix_dance_ik_result.txt")
lines = []


def p(s):
    lines.append(str(s))


def flush():
    with io.open(OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


ANIMS = ["/Game/MV/Motions/侠客行/侠客行-all", "/Game/MV/Motions/侠客行/侠客行"]
IK_BONES = [
    "操作中心", "左足ＩＫ", "右足ＩＫ", "左足ik親", "右足ik親",
    "左つま先ＩＫ", "右つま先ＩＫ", "左足ＩＫＬ", "右足ＩＫＲ",
]

for PATH in ANIMS:
    p("=" * 60)
    p("ANIM: %s" % PATH)
    anim = unreal.EditorAssetLibrary.load_asset(PATH)
    if not anim:
        p("  NOT FOUND")
        continue
    removed = []
    for bone in IK_BONES:
        try:
            keys = unreal.AnimationLibrary.get_position_keys(anim, bone)
        except Exception:
            p("  %s 无此轨" % bone)
            continue
        if len(keys) <= 1:
            try:
                unreal.AnimationLibrary.remove_bone_track(anim, bone)
                removed.append("%s(静止,%d帧)" % (bone, len(keys)))
            except Exception as e:
                p("  remove %s err: %s" % (bone, e))
        else:
            p("  %s 有 %d 帧(非静止), 保留" % (bone, len(keys)))
    p("  删除: %s" % (removed or "无"))
    ok = unreal.EditorAssetLibrary.save_asset(PATH, only_if_is_dirty=True)
    p("  saved: %s" % ok)
    flush()

print("[FixDanceIK] done")

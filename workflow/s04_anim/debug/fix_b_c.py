# -*- coding: utf-8 -*-
"""补充修复: B. 侠客行-all 删除全静止 MMD IK 骨轨  C. 两个序列绑定检查"""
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
OUT = report_path("fix_b_c_result.txt")
lines = []


def p(s):
    lines.append(str(s))


def flush():
    with io.open(OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


DANCE = "/Game/MV/Motions/侠客行/侠客行-all"
SEQS = [
    "/Game/MV/彩虹节拍/Sequences/MV_LanRuo",
    "/Game/MV/彩虹节拍/Sequences/MV_LanYing",
]
IK_BONES = [
    "操作中心", "左足ＩＫ", "右足ＩＫ", "左足ik親", "右足ik親",
    "左つま先ＩＫ", "右つま先ＩＫ", "左足ＩＫＬ", "右足ＩＫＲ",
]

# ---------------- B. 删除全静止 IK 骨轨 ----------------
p("=" * 60)
p("DANCE: %s" % DANCE)
anim = unreal.EditorAssetLibrary.load_asset(DANCE)
if not anim:
    p("  NOT FOUND")
else:
    names = []
    for fn in ("get_bone_track_names", "get_bone_names"):
        if hasattr(unreal.AnimationLibrary, fn):
            names = list(getattr(unreal.AnimationLibrary, fn)(anim))
            p("  API: AnimationLibrary.%s -> %d 轨" % (fn, len(names)))
            break
    if not names:
        p("  无可用骨轨枚举 API, 属性: %s" % [a for a in dir(unreal.AnimationLibrary) if "bone" in a.lower()])
    removed = []
    for bone in names:
        if bone not in IK_BONES:
            continue
        keys = unreal.AnimationLibrary.get_position_keys(anim, bone)
        if len(keys) <= 1:
            try:
                unreal.AnimationLibrary.remove_bone_track(anim, bone)
                removed.append("%s(静止,%d帧)" % (bone, len(keys)))
            except Exception as e:
                p("  remove %s err: %s" % (bone, e))
    p("  删除: %s" % (removed or "无(没有全静止的 IK 轨)"))
    ok = unreal.EditorAssetLibrary.save_asset(DANCE, only_if_is_dirty=True)
    p("  saved: %s" % ok)
flush()

# ---------------- C. 序列绑定检查 ----------------
for SEQ in SEQS:
    p("=" * 60)
    p("SEQ: %s" % SEQ)
    try:
        seq = unreal.EditorAssetLibrary.load_asset(SEQ)
        if not seq:
            p("  NOT FOUND")
            continue
        ms = unreal.MovieSceneSequenceExtensions.get_movie_scene(seq)
        for binding in unreal.MovieSceneSequenceExtensions.get_bindings(seq):
            gt = unreal.MovieSceneBindingExtensions.get_tracks(binding)
            for t in gt:
                cname = t.get_class().get_name()
                if cname == "MovieSceneSkeletalAnimationTrack":
                    anims = []
                    for s in unreal.MovieSceneTrackExtensions.get_sections(t):
                        try:
                            a = s.get_editor_property("params").get_editor_property("animation")
                            anims.append(a.get_name() if a else "None")
                        except Exception:
                            anims.append("?")
                    p("  binding '%s' SkeletalTrack anims=%s" % (
                        unreal.MovieSceneBindingExtensions.get_display_name(binding), anims))
        masters = [t.get_class().get_name() for t in ms.get_master_tracks()] if hasattr(ms, "get_master_tracks") else []
        p("  master tracks: %s" % masters)
    except Exception as e:
        p("  err: %s" % e)
flush()

print("[FixBC] done")

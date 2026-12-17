# -*- coding: utf-8 -*-
"""把 MV_LanRuo 的舞蹈轨从损坏的 侠客行-all 换成健康的 侠客行 + 侠客行_Expression
前置检查: 两个动画的 skeleton 必须是 lanruo_Apose_Skeleton, 否则不修改只报告"""
import io
import os
import unreal

OUT = os.path.join(unreal.Paths.convert_relative_path_to_full(
    unreal.Paths.project_saved_dir()), "rebind_dance_result.txt")
lines = []


def p(s):
    lines.append(str(s))


def flush():
    with io.open(OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


SEQ_PATH = "/Game/MV/彩虹节拍/Sequences/MV_LanRuo"
DANCE = "/Game/MV/Motions/侠客行/侠客行"
EXPR = "/Game/MV/Motions/侠客行/侠客行_Expression"

# 1. 骨架检查
ok = True
for path in (DANCE, EXPR):
    anim = unreal.EditorAssetLibrary.load_asset(path)
    if not anim:
        p("%s NOT FOUND" % path)
        ok = False
        continue
    sk = anim.get_editor_property("skeleton").get_name()
    p("%s -> skeleton=%s" % (path, sk))
    if sk != "lanruo_Apose_Skeleton":
        p("  骨架不匹配, 不换轨")
        ok = False
if not ok:
    flush()
    raise SystemExit("[RebindDance] skeleton mismatch, aborted")

dance = unreal.EditorAssetLibrary.load_asset(DANCE)
expr = unreal.EditorAssetLibrary.load_asset(EXPR)

# 2. 改 MV_LanRuo
seq = unreal.EditorAssetLibrary.load_asset(SEQ_PATH)
if not seq:
    p("SEQ NOT FOUND")
    flush()
    raise SystemExit("[RebindDance] no seq")

changed = []
bindings = unreal.MovieSceneSequenceExtensions.get_bindings(seq)
for binding in bindings:
    bname = unreal.MovieSceneBindingExtensions.get_display_name(binding)
    if "LanRuo" not in bname:
        continue
    for t in unreal.MovieSceneBindingExtensions.get_tracks(binding):
        if t.get_class().get_name() != "MovieSceneSkeletalAnimationTrack":
            continue
        for s in unreal.MovieSceneTrackExtensions.get_sections(t):
            try:
                params = s.get_editor_property("params")
                old = params.get_editor_property("animation")
                old_name = old.get_name() if old else "None"
                if old_name == "侠客行-all":
                    params.set_editor_property("animation", dance)
                    s.set_editor_property("params", params)
                    changed.append("%s dance: 侠客行-all -> 侠客行" % bname)
            except Exception as e:
                p("  section err: %s" % e)

# 3. 表情轨: 若无 侠客行_Expression 轨则提示(表情轨结构复杂, 先检查现状)
p("changed: %s" % (changed or "无"))
saved = unreal.EditorAssetLibrary.save_asset(SEQ_PATH, only_if_is_dirty=True)
p("saved: %s" % saved)

# 4. 验证
seq2 = unreal.EditorAssetLibrary.load_asset(SEQ_PATH)
for binding in unreal.MovieSceneSequenceExtensions.get_bindings(seq2):
    bname = unreal.MovieSceneBindingExtensions.get_display_name(binding)
    for t in unreal.MovieSceneBindingExtensions.get_tracks(binding):
        if t.get_class().get_name() != "MovieSceneSkeletalAnimationTrack":
            continue
        for s in unreal.MovieSceneTrackExtensions.get_sections(t):
            try:
                a = s.get_editor_property("params").get_editor_property("animation")
                p("verify binding '%s': %s" % (bname, a.get_name() if a else "None"))
            except Exception:
                pass
flush()
print("[RebindDance] done")

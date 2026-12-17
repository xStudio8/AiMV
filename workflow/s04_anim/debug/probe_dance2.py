# -*- coding: utf-8 -*-
"""探针 v2: 自发现骨骼轨 API 并采样 侠客行-all"""
import io
import os
import unreal

OUT = os.path.join(unreal.Paths.convert_relative_path_to_full(
    unreal.Paths.project_saved_dir()), "probe_dance2_result.txt")
lines = []


def p(s):
    lines.append(str(s))


def flush():
    with io.open(OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


ANIM = "/Game/MV/Motions/侠客行/侠客行-all"
BONES = ["センター", "グルーブ", "上半身", "左足", "右足", "左ひざ", "右ひざ",
         "左足首", "右足首", "左腕", "右腕"]

# 1. 枚举候选 API
for mod_name in ("AnimationLibrary", "AnimationBlueprintLibrary", "AnimationModifierLibrary"):
    mod = getattr(unreal, mod_name, None)
    if mod is None:
        continue
    fns = [a for a in dir(mod) if any(k in a.lower() for k in ("key", "bone", "track"))]
    p("%s: %s" % (mod_name, fns))
p("anim props: %s" % [a for a in dir(anim) if "bone" in a.lower() or "track" in a.lower()]
  if (anim := unreal.EditorAssetLibrary.load_asset(ANIM)) else "NOT FOUND")
flush()

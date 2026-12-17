# -*- coding: utf-8 -*-
"""探针 v6: 内省骨骼 API + 资产标签 + get_raw_track_data"""
import io
import os
import unreal

OUT = os.path.join(unreal.Paths.convert_relative_path_to_full(
    unreal.Paths.project_saved_dir()), "probe_dance6_result.txt")
lines = []


def p(s):
    lines.append(str(s))


def flush():
    with io.open(OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


ANIM = "/Game/MV/Motions/侠客行/侠客行-all"
anim = unreal.EditorAssetLibrary.load_asset(ANIM)
p("anim=%s" % (anim.get_name() if anim else "NOT FOUND"))

# 1. 资产注册表标签
ar = unreal.AssetRegistryHelpers.get_asset_registry()
a = ar.get_asset_by_object_path("/Game/MV/Motions/侠客行/侠客行-all.侠客行-all")
if a:
    try:
        tags = a.get_tags_and_values()
        for tag in tags.property_names():
            p("  tag[%s]=%s" % (tag, tags.get_field(tag)))
    except Exception as e:
        p("tags err: %s" % e)
else:
    p("资产不在注册表")

# 2. API 内省
for cls_name in ("Skeleton", "SkeletalMeshLibrary", "AnimSequence", "AnimationAsset"):
    cls = getattr(unreal, cls_name, None)
    if cls is None:
        continue
    fns = [x for x in dir(cls) if any(k in x.lower() for k in ("bone", "track", "name"))]
    p("%s: %s" % (cls_name, fns))

# 3. raw track data 试探
for b in ["センター", "左足", "Center", "J_Bip_C_Hips"]:
    try:
        d = unreal.AnimationLibrary.get_raw_track_data(anim, b)
        p("raw_track %s: len=%d" % (b, len(d) if d else 0))
    except Exception as e:
        p("raw_track %s ERR: %s" % (b, str(e)[:100]))
flush()
print("[ProbeDance6] done")

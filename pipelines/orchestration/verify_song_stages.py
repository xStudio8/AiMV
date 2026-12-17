# -*- coding: utf-8 -*-
"""重开地图验证：阶段 Actor 标记与子关卡挂载持久化（读 MV_SONG_ID）。"""
import json
import os
import unreal

SONG = os.environ.get("MV_SONG_ID", "rock_fushi")
ROOT = "/Game/MV/Maps/" + SONG
STAGES = ["s01_preprod", "s02_model", "s03_rig", "s04_anim", "s05_set", "s06_pcg",
          "s07_fx", "s08_light", "s09_camera", "s10_color", "s11_render", "s12_post"]
L = {"song": SONG, "stages": [], "assemble": {}}


def labels_in_world():
    return [a.get_actor_label() for a in unreal.EditorLevelLibrary.get_all_level_actors()]


# 逐图重开验证标记 Actor
for stage in STAGES:
    path = ROOT + "/" + stage
    unreal.EditorLevelLibrary.load_level(path)
    labels = labels_in_world()
    tag = "MVStage_" + stage
    L["stages"].append({"stage": stage, "tag": tag, "found": tag in labels,
                        "actor_count": len(labels)})

# 总装图重开验证子关卡
master = ROOT + "/MV_FullAssemble"
unreal.EditorLevelLibrary.load_level(master)
world = unreal.EditorLevelLibrary.get_editor_world()
levels = unreal.EditorLevelUtils.get_levels(world)
streaming = []
try:
    for s in world.get_editor_property("streaming_levels"):
        try:
            streaming.append(s.get_editor_property("world_asset").get_path_name())
        except Exception:
            pass
except Exception as e:
    streaming = ["<error: %s>" % e]
manifest = [a for a in unreal.EditorLevelLibrary.get_all_level_actors()
            if a.get_actor_label() == "MVFullAssemble_Manifest"]
tags = []
if manifest:
    tags = [str(t) for t in manifest[0].get_editor_property("tags")]
L["assemble"] = {"level_count": len(levels), "streaming_levels": streaming,
                 "manifest_found": bool(manifest), "manifest_tags": tags}

import time as _t
_vd = os.path.join(unreal.Paths.project_dir(), "Saved", "MV", "Log",
                   _t.strftime("%Y%m%d"), "s01_preprod")
os.makedirs(_vd, exist_ok=True)
out = os.path.join(_vd, SONG + "_reopen_verify.json")
with open(out, "w", encoding="utf-8") as f:
    json.dump(L, f, ensure_ascii=False, indent=2)

# -*- coding: utf-8 -*-
"""S3 fill 驱动: 三首歌循环调 mv_pipeline_sections_fill.main()（Fritia 模型）。"""
import sys
import os

_HERE = os.path.dirname(os.path.abspath(__file__))
_MV = os.path.dirname(_HERE)
sys.path.insert(0, _MV)
sys.path.insert(0, os.path.join(_MV, "pipelines"))

import unreal  # noqa: E402

from pipelines.sections import mv_pipeline_sections_fill as fill  # noqa: E402

FRITIA = "/Game/Characters/NPR/Fritia/Fritia"
SONGS = [
    ("秦王破阵歌", os.path.join(_MV, "workflow", "s01_preprod", "examples", "秦王破阵歌.json")),
    ("青云之恋", os.path.join(_MV, "workflow", "s01_preprod", "examples", "青云之恋.json")),
    ("最初的翅膀", os.path.join(_MV, "workflow", "s01_preprod", "examples", "最初的翅膀.json")),
]

from mv_common import log  # noqa: E402

OUTFIT_MAP = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "contract", "outfit_map.json"))


def load_outfit(name):
    """查组合表; 无条目回退 Fritia 默认。"""
    import json
    try:
        with open(OUTFIT_MAP, encoding="utf-8") as f:
            m = json.load(f).get(name) or {}
    except Exception as e:
        log("[FDRV] outfit_map 读取失败, 回退默认: %r" % e)
        m = {}
    return {
        "CHAR_MESH": m.get("char_mesh") or "/Game/Characters/NPR/Fritia/Fritia",
        "STAGE_MAP": m.get("stage_map") or "/Game/MV/Maps/MV_Stage",
        "ACTOR_LABEL": m.get("actor_label") or "Fritia",
    }


results = []
for song, json_path in SONGS:
    log("[FDRV] ===== song: %s =====" % song)
    cfg = load_outfit(song)
    fill.CONFIG["MV_NAME"] = song
    fill.CONFIG["CHAR_MESH"] = cfg["CHAR_MESH"]
    fill.CONFIG["MUSIC"] = "/Game/MV/Music/%s音频" % song
    fill.CONFIG["STAGE_MAP"] = cfg["STAGE_MAP"]
    fill.CONFIG["ACTOR_LABEL"] = cfg["ACTOR_LABEL"]
    sys.argv = ["mv_pipeline_sections_fill.py", "--json", json_path]
    try:
        fill.main()
        results.append((song, "DONE"))
    except SystemExit as e:
        results.append((song, "exit=%s" % e.code))
    except Exception as e:
        import traceback
        log("[FDRV] song %s failed: %r" % (song, e))
        log(traceback.format_exc())
        results.append((song, "FAIL"))

for song, st in results:
    log("[FDRV] RESULT: %s -> %s" % (song, st))

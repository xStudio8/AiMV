# -*- coding: utf-8 -*-
"""多歌曲 S3 填充驱动（UE commandlet）。

逐首注入 CONFIG 后调用 mv_pipeline_sections_fill.main()，
按 outfit_map.json 的角色映射填充 CameraCut + 灯光。
MV_DRY=1 时只构建不保存。

用法:
  UnrealEditor-Cmd.exe VirtualStudio.uproject -run=pythonscript \
    -script="Scripts/MV/pipelines/sections/mv_pipeline_sections_fill_batch.py" -unattended -nopause -nullrhi -stdout
环境变量:
  MV_SONGS  逗号分隔歌名列表（默认 4 首新歌）
"""
import io
import json
import os
import sys
import time
import traceback

import unreal

MV = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PROJ = os.path.dirname(MV)  # <工程根>
for p in (MV, os.path.join(MV, "pipelines")):
    if p not in sys.path:
        sys.path.insert(0, p)
EX = os.path.join(MV, "workflow", "s01_preprod", "examples")
DRY = os.environ.get("MV_DRY") == "1"
import mv_log
OUTDIR = mv_log.log_dir(stage="s05_set")
OUT = os.path.join(OUTDIR, "multi_song_fill%s.txt" % ("_dry" if DRY else ""))

import mv_common
from pipelines.sections import mv_pipeline_sections_fill as pf

with io.open(os.path.join(MV, "contract", "outfit_map.json"), encoding="utf-8") as f:
    OUTFIT = json.load(f)
# 默认 4 首新歌；MV_SONGS 环境变量可覆盖
SONGS = (os.environ.get("MV_SONGS") or
         "星海信笺,雪落长安,钢铁心跳,晴空便利店").split(",")
L = ["MV S3 填充  %s  DRY=%s" % (time.strftime("%Y-%m-%d %H:%M:%S"), DRY),
     "=" * 78]

for song in SONGS:
    mv_common.RESULTS[:] = []
    mv_common.DETAIL[:] = []
    o = OUTFIT.get(song) or {}
    pf.CONFIG = {
        "MV_NAME": song,
        "CHAR_MESH": o.get("char_mesh", ""),
        "MUSIC": "/Game/MV/Music/%s音频" % song,
        "FPS": 30,
        "ACTOR_LABEL": o.get("actor_label", ""),
        "SPAWN_LOC": (0.0, 0.0, 0.0),
        "SPAWN_YAW": 0.0,
    }
    sys.argv = ["mv_pipeline_sections_fill.py", "--json", os.path.join(EX, song + ".json")] + \
        (["--dry"] if DRY else [])
    t0 = time.time()
    rc = None
    err = ""
    try:
        pf.main()
        rc = 0
    except SystemExit as e:
        rc = e.code
    except Exception:
        rc = -1
        err = traceback.format_exc().rstrip()
    L.append("%-8s rc=%-3s %5.1fs mesh=%s" % (song, rc, time.time() - t0,
                                              pf.CONFIG["CHAR_MESH"]))
    if err:
        L.append(err)

L.append("=" * 78)
L.append("SONGS=%d" % len(SONGS))
with io.open(OUT, "w", encoding="utf-8") as f:
    f.write("\n".join(L) + "\n")
unreal.log("[FILLBATCH] DRY=%s -> %s" % (DRY, OUT))

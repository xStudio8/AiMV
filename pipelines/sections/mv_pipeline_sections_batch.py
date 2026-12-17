# -*- coding: utf-8 -*-
"""多歌曲 MV 序列装配驱动（UE commandlet）。

只做 S1+S2：建/复用 Master + SEC_* 子序列、接 SubTrack、写 marker、对齐音频帧。
不跑 S3 填镜头内容，不跑 MRQ 渲染。MV_DRY=1 时只构建不保存。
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
if MV not in sys.path:
    sys.path.insert(0, MV)
PIPELINES = os.path.join(MV, "pipelines")
if PIPELINES not in sys.path:
    sys.path.insert(0, PIPELINES)
EX = os.path.join(MV, "workflow", "s01_preprod", "examples")
DRY = os.environ.get("MV_DRY") == "1"
import mv_log
OUTDIR = mv_log.log_dir(stage="s05_set")
OUT = os.path.join(OUTDIR, "multi_song_sequence_build%s.txt" % ("_dry" if DRY else ""))

from pipelines.sections import mv_pipeline_sections as ps
import ue.common as mv_common
from contract import sections as sec

with io.open(os.path.join(MV, "contract", "outfit_map.json"), encoding="utf-8") as f:
    OUTFIT = json.load(f)
MESH_FIX = {"/Game/Characters/MMD/Fritia/Fritia": "/Game/Characters/NPR/Fritia/Fritia"}
# 默认首任歌曲；可用环境变量 MV_SONGS 覆盖（逗号分隔），便于批量编排新歌
SONGS = (os.environ.get("MV_SONGS") or "彩虹节拍,秦王破阵歌,青云之恋,最初的翅膀").split(",")
L = ["MV 序列装配  %s  DRY=%s  MV_MIN_COMMIT_GB=%s" %
     (time.strftime("%Y-%m-%d %H:%M:%S"), DRY, os.environ.get("MV_MIN_COMMIT_GB")), "=" * 78]

for song in SONGS:
    # 每首独立结算: RESULTS/DETAIL 是 ue.common 模块级状态, 不重置会被上一首污染
    mv_common.RESULTS[:] = []
    mv_common.DETAIL[:] = []
    jp = os.path.join(EX, "sections.json" if song == "彩虹节拍" else song + ".json")
    mesh = MESH_FIX.get((OUTFIT.get(song) or {}).get("char_mesh", ""),
                        (OUTFIT.get(song) or {}).get("char_mesh", ""))
    music = "/Game/MV/Music/%s音频" % song
    ps.CONFIG = {"MV_NAME": song, "CHAR_MESH": mesh, "MUSIC": music, "FPS": 30}
    argv = ["mv_pipeline_sections.py", "--json", jp] + (["--dry"] if DRY else [])
    sys.argv = argv
    t0 = time.time()
    rc = None
    err = ""
    try:
        ps.main()
        rc = 0
    except SystemExit as e:
        rc = e.code
    except Exception:
        rc = -1
        err = traceback.format_exc().rstrip()
    L.append("%-8s rc=%-3s %5.1fs mesh=%s music=%s" % (song, rc, time.time() - t0, mesh, music))
    if err:
        L.append(err)

L.append("=" * 78)
L.append("SONGS=%d" % len(SONGS))
with io.open(OUT, "w", encoding="utf-8") as f:
    f.write("\n".join(L) + "\n")
unreal.log("[SEQBUILD] DRY=%s -> %s" % (DRY, OUT))

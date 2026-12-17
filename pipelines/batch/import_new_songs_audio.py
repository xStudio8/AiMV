# -*- coding: utf-8 -*-
"""按 contract/outfit_map.json 导入歌曲音频（UE commandlet）。

读 MV_SONGS 环境变量指定的歌名列表（默认全部），从条目 audio_src 指向的
源文件导入为 /Game/MV/Music/<歌名>音频 的 SoundWave。
用法:
  UnrealEditor-Cmd.exe VirtualStudio.uproject -run=pythonscript \
    -script="Scripts/MV/pipelines/batch/import_new_songs_audio.py" -unattended -nopause -nullrhi -stdout
幂等: 已存在同名 SoundWave 则跳过。
"""
import io
import json
import os
import sys
import time

import unreal

PROJ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__))))))
MV = os.path.join(PROJ, "Scripts", "MV")
if MV not in sys.path:
    sys.path.insert(0, MV)

DEST_PKG = "/Game/MV/Music/%s音频"

# 报告落点: Saved/MV/Log/<日期>/import_songs_report.txt（编排器按此判定成败）
import mv_log
from contract.paths import resolve
_REPORT = mv_log.report_path("import_songs_report.txt")
_RL = ["音频导入  %s" % time.strftime("%Y-%m-%d %H:%M:%S"), "=" * 60]

with io.open(os.path.join(MV, "contract", "outfit_map.json"), encoding="utf-8") as f:
    OUTFIT = json.load(f)
SONGS = (os.environ.get("MV_SONGS") or ",".join(OUTFIT)).split(",")

atools = unreal.AssetToolsHelpers.get_asset_tools()
rc_all = 0
for song in SONGS:
    src = (OUTFIT.get(song) or {}).get("audio_src")
    if not src:
        _RL.append("%-8s SKIP 无 audio_src" % song)
        continue
    src = resolve(src)
    pkg = DEST_PKG % song
    try:
        if unreal.EditorAssetLibrary.does_asset_exist(pkg):
            _RL.append("%-8s OK 已存在,跳过" % song)
            unreal.log("[ImportSongs] %s 已存在, 跳过" % pkg)
            continue
        if not os.path.exists(src):
            _RL.append("%-8s FAIL 源文件不存在: %s" % (song, src))
            unreal.log("[ImportSongs] [err] 源文件不存在: %s" % src)
            rc_all = 1
            continue
        task = unreal.AssetImportTask()
        task.filename = src
        task.destination_path = "/Game/MV/Music"
        task.destination_name = "%s音频" % song
        task.automated = True
        task.replace_existing = False
        task.save = True
        atools.import_asset_tasks([task])
        ok = unreal.EditorAssetLibrary.does_asset_exist(pkg)
        _RL.append("%-8s %s" % (song, "OK" if ok else "FAIL 导入后资产不存在"))
        unreal.log("[ImportSongs] %s <- %s : %s" % (pkg, src, "OK" if ok else "FAIL"))
        if not ok:
            rc_all = 1
    except Exception:
        import traceback
        _RL.append("%-8s FAIL %s" % (song, traceback.format_exc()))
        unreal.log_error("[ImportSongs] %s 导入异常:\n%s" % (song, traceback.format_exc()))
        rc_all = 1

if not unreal.EditorAssetLibrary.save_directory("/Game/MV/Music", only_if_is_dirty=True):
    unreal.log("[ImportSongs] save_directory 返回 False (可能无脏资产)")
_RL.append("=" * 60)
_RL.append("rc=%d" % rc_all)
with io.open(_REPORT, "w", encoding="utf-8") as f:
    f.write("\n".join(_RL) + "\n")
unreal.log("[ImportSongs] DONE rc=%d" % rc_all)

# -*- coding: utf-8 -*-
"""逐歌 Master 组装：创建 MV_Master_<模型> 总轴并嵌套引用 fill 产出的 SEC_*。

模块功能：读 workflow/s01_preprod/examples/<歌名>.json 的段落表 +
contract/outfit_map.json 的 char_mesh，按 contract/sections.py 的
master_seq_path / section_seq_path 契约创建/更新 Master LevelSequence：
SubTrack 逐段引用 SEC_*（段内局部时间轴），播放范围 = 全段帧数和。
SEC_* 需已由 mv_pipeline_sections_fill(_batch).py 产出。

调用（编辑器命令行，本机实测范式）:
  MV_SONGS=雪落长安 UnrealEditor-Cmd.exe VirtualStudio.uproject \
    -run=pythonscript -script=<本文件绝对路径> -nullrhi -unattended -nopause -projectonly
报告: <项目>/Saved/MV/Log/<YYYYMMDD>/MasterAssemble_result.txt（ue.log 统一出口）
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MV = os.path.dirname(HERE)
if MV not in sys.path:
    sys.path.insert(0, MV)

import unreal

from ue.log import report_path
from contract.sections import master_seq_path, section_seq_path

SONGS = [s for s in os.environ.get("MV_SONGS", "").split(",") if s]
FPS = 30

L = []


def p(m):
    L.append(str(m))
    unreal.log("[MASSEMBLE] %s" % m)


def main():
    outfits = json.load(open(os.path.join(MV, "contract", "outfit_map.json"), encoding="utf-8"))
    outfits = outfits.get("songs", outfits)
    at = unreal.AssetToolsHelpers.get_asset_tools()
    eal = unreal.EditorAssetLibrary
    fails = 0
    for song in SONGS:
        cfg = outfits.get(song)
        if not cfg:
            p("[%s] FAIL outfit_map 无此歌" % song)
            fails += 1
            continue
        spec = json.load(open(os.path.join(
            MV, "workflow", "s01_preprod", "examples", song + ".json"), encoding="utf-8"))
        master_path = master_seq_path(song, cfg["char_mesh"])
        master_dir = os.path.dirname(master_path)
        eal.make_directory(master_dir)

        if not eal.does_asset_exist(master_path):
            at.create_asset(os.path.basename(master_path), master_dir,
                            unreal.LevelSequence, unreal.LevelSequenceFactoryNew())
            p("[%s] created %s" % (song, master_path))
        master = eal.load_asset(master_path)
        master.set_display_rate(unreal.FrameRate(FPS, 1))
        master.set_playback_start(0)

        for t in list(master.get_tracks()):
            master.remove_track(t)
        sub_track = master.add_track(unreal.MovieSceneSubTrack)
        cum = 0
        n_sub = 0
        for sec in spec["sections"]:
            length = int(round((sec["end"] - sec["start"]) * FPS))
            sub_path = section_seq_path(song, sec["id"])
            sub = eal.load_asset(sub_path)
            if sub is None:
                p("[%s] WARN SEC 缺失 %s" % (song, sub_path))
            else:
                sub_track.add_sequence(sub, cum)
                n_sub += 1
            cum += length
        master.set_playback_end(max(cum, 1))
        eal.save_asset(master, only_if_is_dirty=False)
        p("[%s] %s subs=%d frames=0-%d" % ("OK" if n_sub == len(spec["sections"]) else "WARN",
                                           master_path, n_sub, cum))
        if n_sub != len(spec["sections"]):
            fails += 1
    return fails


fails = main()
_out = report_path("MasterAssemble_result.txt")
with open(_out, "w", encoding="utf-8") as f:
    f.write("\n".join(L) + "\n")
print("REPORT=%s" % _out)
if fails:
    sys.exit(1)

# -*- coding: utf-8 -*-
"""MV_Stage 灯光任务驱动: 完整编辑器会话 (-ExecutePythonScript) 一次性执行。

流程: 加载 MV_Stage → _stage_lighting.run() → 回读 SEC_* 绑定/关键帧写报告
      → 保存关卡与资产 → 退出编辑器。
报告: Saved/MV/Log/<YYYYMMDD>/_stage_lighting_result.txt
"""
import os
import sys
import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import unreal
import mv_paths as P
from mv_common import load_level, get_world, save_level
import _stage_lighting as SL

SEQX = unreal.MovieSceneSequenceExtensions
TRKX = unreal.MovieSceneTrackExtensions

import mv_log
REPORT = mv_log.report_path("_stage_lighting_result.txt")
REPORT = os.path.normpath(REPORT)
L = []


def report(msg):
    L.append(str(msg))
    unreal.log("[STAGELT-DRV] %s" % msg)


def verify(seq_path, label):
    seq = unreal.EditorAssetLibrary.load_asset(seq_path)
    if seq is None:
        report("MISSING %s" % seq_path)
        return
    names = {b.get_name(): b for b in SEQX.get_bindings(seq)}
    row = ["%s:" % label]
    for need in ("MV_KeyLight", "MV_RimA", "MV_RimB"):
        b = names.get(need)
        if b is None:
            row.append("%s=NO_BINDING" % need)
            continue
        fts = [t for t in b.get_tracks()
               if t.get_class().get_name() == "MovieSceneFloatTrack"]
        nkeys = 0
        for t in fts:
            for s in TRKX.get_sections(t):
                try:
                    for ch in unreal.MovieSceneSectionExtensions.get_channels_by_type(
                            s, unreal.MovieSceneScriptingFloatChannel):
                        nkeys += ch.get_num_keys()
                except Exception:
                    pass
        row.append("%s=float_tracks=%d keys=%d" % (need, len(fts), nkeys))
    report("  ".join(row))


def main():
    load_level("/Game/MV/Maps/MV_Stage")
    world = get_world()
    report("world=%s" % world.get_path_name())

    SL.run()

    # 回读验证: possessable 绑定存在 + float 轨关键帧数
    with open(P.SECTIONS_JSON, "r", encoding="utf-8") as f:
        import json
        d = json.load(f)
    for sec in d["sections"]:
        verify(P.section_seq_game(sec["id"]), "SEC_%s(%s)" % (sec["id"], sec.get("light")))

    # 落盘: 关卡 + 全部 SEC
    ok_lvl = save_level()
    report("save_level=%s" % ok_lvl)

    os.makedirs(os.path.dirname(REPORT), exist_ok=True)
    with open(REPORT, "w", encoding="utf-8") as f:
        f.write("\n".join(L))
    unreal.log("[STAGELT-DRV] report=%s" % REPORT)

    unreal.EditorAssetLibrary.save_directory("/Game/MV/Sequences/彩虹节拍/Sections",
                                             only_if_is_dirty=True)
    unreal.log("[STAGELT-DRV] done, quitting")
    unreal.SystemLibrary.quit_editor()


main()

# -*- coding: utf-8 -*-
"""修复 ShotViz_MasterSeq 引用的缺失模板序列 ShotViz_Board。

原理: 13 张分镜由模板序列 ShotViz_Board 复制而来, 原件丢失导致
MasterSeq 与各分镜的引用报"缺失"。直接用 EditorAssetLibrary.duplicate_asset
从 ShotViz_Board_1 复制出该路径的正确包(内部包名由 UE 修正),
MasterSeq 的引用即自然解析, 无需动轨道。

用法:
  UnrealEditor-Cmd.exe VirtualStudio.uproject -run=pythonscript \
    -script="Scripts/MV/workflow/s01_preprod/fix_shotviz_master.py" -unattended -nopause -nullrhi -stdout
幂等: 目标已存在则跳过。
"""
import os
import sys

import unreal

_MV = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _MV not in sys.path:
    sys.path.insert(0, _MV)
import mv_log  # noqa: E402
SRC = "/Game/PhysicsBasedShotviz/Cine/Shots/ShotViz_Board_1"
DST = "/Game/PhysicsBasedShotviz/Cine/Shots/ShotViz_Board"


def main():
    if unreal.EditorAssetLibrary.does_asset_exist(DST):
        unreal.log("[FixMasterSeq] %s 已存在, 无需修复" % DST)
        return 0
    if not unreal.EditorAssetLibrary.does_asset_exist(SRC):
        unreal.log_error("[FixMasterSeq] 源序列不存在: %s" % SRC)
        return 1
    if not unreal.EditorAssetLibrary.duplicate_asset(SRC, DST):
        unreal.log_error("[FixMasterSeq] 复制失败")
        return 1
    ok = unreal.EditorAssetLibrary.save_asset(DST)
    unreal.log("[FixMasterSeq] %s <- %s : %s" % (DST, SRC, "OK" if ok else "FAIL"))
    try:
        mv_log.write_text("FixShotVizMaster_result.txt",
                          "DST=%s SRC=%s ok=%s" % (DST, SRC, ok), stage="qa")
    except Exception:
        pass
    return 0 if ok else 1


if __name__ == "__main__":
    main()

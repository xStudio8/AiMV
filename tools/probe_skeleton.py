# -*- coding: utf-8 -*-
"""tools/probe_skeleton.py — 一次性探针：打印候选资产的 Skeleton 路径。"""
import glob
import os

import unreal

ROOT = r"D:\Project\VirtualStudio\Content\Animations\RIGIPOFreeAnims"
cands = sorted(glob.glob(os.path.join(ROOT, "**", "*.uasset"), recursive=True))[:40]
# 补充 MorroMotion 动画
cands += sorted(glob.glob(
    r"D:\Project\VirtualStudio\Content\Animations\MorroMotion\**\*.uasset",
    recursive=True))[:20]

for p in cands:
    game = "/Game/" + os.path.relpath(p, r"D:\Project\VirtualStudio\Content").replace("\\", "/")
    game = game[:-len(".uasset")]
    obj = unreal.EditorAssetLibrary.load_asset(game)
    if obj is None:
        continue
    cls = obj.get_class().get_name()
    if cls != "AnimSequence":
        continue
    skel = None
    try:
        skel = obj.get_editor_property("skeleton")
    except Exception:
        pass
    print("[PROBE] %s [%s] -> %s" % (
        game, cls, skel.get_path_name() if skel else "<无>"))

# -*- coding: utf-8 -*-
"""修复: LanYing_MV 动画模式改为 SingleNode(使用动画资产), 解除 ABP 对 Sequencer 驱动的阻挡"""
# 目录重组: 自动上溯定位 MV 根(含 mv_log.py), 与脚本所在层级无关
import os as _os, sys as _sys
_p = _os.path.dirname(_os.path.abspath(__file__))
while _p and not _os.path.isfile(_os.path.join(_p, 'mv_log.py')):
    _q = _os.path.dirname(_p)
    if _q == _p:
        break
    _p = _q
if _p and _p not in _sys.path:
    _sys.path.insert(0, _p)

import unreal

OUT = []


def log(m):
    OUT.append(str(m))
    print("[MVFix2] %s" % m)


sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
if not sub.load_level("/Game/Maps/MV_Stage"):
    log("load fail")
else:
    world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
    actor = None
    for a in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.Actor):
        if a.get_actor_label() == "LanYing_MV":
            actor = a
    if not actor:
        log("NO LanYing_MV")
    else:
        comp = actor.get_components_by_class(unreal.SkeletalMeshComponent)[0]
        dance = unreal.EditorAssetLibrary.load_asset("/Game/MV/Motions/侠客行/侠客行")
        pd = comp.get_editor_property("animation_data")
        pd.set_editor_property("anim_to_play", dance)
        comp.set_editor_property("animation_mode", unreal.AnimationMode.ANIMATION_SINGLE_NODE)
        comp.set_editor_property("animation_data", pd)
        log("mode=%s anim=%s" % (
            comp.get_editor_property("animation_mode"),
            comp.get_editor_property("animation_data").get_editor_property("anim_to_play").get_name()))
        ok = sub.save_current_level()
        log("save map: %s" % ok)

from mv_log import report_path
with open(report_path("MVFix2_result.txt"), "w", encoding="utf-8") as f:
    f.write("\n".join(OUT))

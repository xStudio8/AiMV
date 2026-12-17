# -*- coding: utf-8 -*-
"""探查: 真实骨骼名 + 组件可用的 tick/采样 API"""
import unreal

import os as _os
import sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.dirname(
    _os.path.dirname(_os.path.abspath(__file__))))))  # -> Scripts/MV
import mv_log

OUT = []


def log(m):
    OUT.append(str(m))
    print("[MVProbe2] %s" % m)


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
        log("NO actor")
    else:
        comp = actor.get_components_by_class(unreal.SkeletalMeshComponent)[0]
        names = [str(n) for n in comp.get_all_socket_names()]
        log("socket/bone count=%d" % len(names))
        with open(mv_log.report_path("MVBones.txt"), "w", encoding="utf-8") as f:
            f.write("\n".join(names))
        hits = [n for n in names if any(k in n.lower() for k in ("head", "foot", "hip", "spine", "hand", "pelvis", "root", "center"))]
        log("matches: %s" % hits[:30])
        # 组件 tick 相关方法
        ms = [m for m in dir(comp) if "tick" in m.lower() or "refresh" in m.lower() or "update" in m.lower()]
        log("comp tick/refresh methods: %s" % ms)
        # EditorLevelLibrary tick
        el = [m for m in dir(unreal.EditorLevelLibrary) if "tick" in m.lower()]
        log("ELL tick methods: %s" % el)
        # world 方法
        ws = [m for m in dir(world) if "tick" in m.lower()]
        log("world tick methods: %s" % ws)

with open(mv_log.report_path("MVProbe2_result.txt"), "w", encoding="utf-8") as f:
    f.write("\n".join(OUT))

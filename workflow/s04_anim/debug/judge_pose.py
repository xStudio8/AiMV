# -*- coding: utf-8 -*-
"""诊断 v7: 在地图真实角色上临时单节点播舞蹈, 数值采样判定动画是否正常（不保存地图）"""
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
    print("[MVJudge] %s" % m)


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
        comps = actor.get_components_by_class(unreal.SkeletalMeshComponent)
        comp = comps[0]
        # 备份当前动画状态
        old_mode = comp.get_editor_property("animation_mode")
        old_cls = comp.get_editor_property("anim_class")
        log("backup: mode=%s class=%s" % (old_mode, old_cls.get_name() if old_cls else None))

        anim = unreal.EditorAssetLibrary.load_asset("/Game/MV/Motions/侠客行/侠客行")
        pd = comp.get_editor_property("animation_data")
        pd.set_editor_property("anim_to_play", anim)
        comp.set_editor_property("animation_mode", unreal.AnimationMode.ANIMATION_SINGLE_NODE)
        comp.set_editor_property("animation_data", pd)
        comp.set_editor_property("visibility_based_anim_tick_option",
                                 unreal.VisibilityBasedAnimTickOption.ALWAYS_TICK_POSE_AND_REFRESH_BONES)

        cand = ["head", "head_01", "neck_01", "spine_03", "spine_02", "hips", "pelvis",
                "foot_l", "foot_r", "foot_01_l", "foot_01_r", "hand_l", "hand_01_l"]
        found = [b for b in cand if comp.does_socket_exist(b)]
        log("bones: %s" % found)

        for t in (0.5, 3.0, 10.0, 30.0):
            try:
                comp.set_position(t, False)
                comp.tick_component(0.016)
                vals = []
                for b in found:
                    loc = comp.get_socket_transform(b).translation
                    vals.append("%s=%.0f" % (b, loc.z))
                log("t=%.1fs %s" % (t, " ".join(vals)))
            except Exception as e:
                log("t=%.1f err: %s" % (t, e))

        # 还原（不保存地图）
        comp.set_editor_property("animation_mode", old_mode)
        comp.set_editor_property("anim_class", old_cls)
        log("restored anim state (map not saved)")

from mv_log import report_path
with open(report_path("MVJudge_result.txt"), "w", encoding="utf-8") as f:
    f.write("\n".join(OUT))
print("[MVJudge] done")

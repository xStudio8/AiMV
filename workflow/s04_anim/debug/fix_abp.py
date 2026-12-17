# -*- coding: utf-8 -*-
"""修复: 给 MV_Stage 的 LanYing_MV 挂上 ABP_Post_LanYing 动画蓝图并保存"""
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

REPORT = []


def log(msg):
    REPORT.append(str(msg))
    print("[MVFix] %s" % msg)


def main():
    if not unreal.EditorLevelLibrary.load_level("/Game/Maps/MV_Stage"):
        log("load MV_Stage failed")
        return
    actors = unreal.GameplayStatics.get_all_actors_of_class(
        unreal.EditorLevelLibrary.get_editor_world(), unreal.Actor)
    target = next((a for a in actors if a.get_actor_label() == "LanYing_MV"), None)
    if not target:
        log("NO LanYing_MV")
        return

    # ABP 的生成类 (xxx_C)
    abp_cls = unreal.load_object(None, "/Game/Character/LanYing/Rig/ABP_Post_LanYing.ABP_Post_LanYing_C")
    if abp_cls is None:
        log("cannot load ABP generated class")
        return
    log("ABP class loaded: %s" % abp_cls.get_name())

    for comp in target.get_components_by_class(unreal.SkeletalMeshComponent):
        comp.set_editor_property("animation_mode", unreal.AnimationMode.ANIMATION_BLUEPRINT)
        comp.set_editor_property("anim_class", abp_cls)
        inst = comp.get_anim_instance()
        log("comp=%s -> anim_class=%s instance=%s" % (
            comp.get_name(), comp.get_editor_property("anim_class").get_name(),
            inst.get_class().get_name() if inst else None))

    ok = unreal.EditorLevelLibrary.save_current_level()
    log("save map: %s" % ok)


main()
from mv_log import report_path
with open(report_path("fix_abp_result.txt"), "w", encoding="utf-8") as f:
    f.write("\n".join(REPORT))
print("[MVFix] done")

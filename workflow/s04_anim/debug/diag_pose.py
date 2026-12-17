# -*- coding: utf-8 -*-
"""诊断 v6: 加载 MV_Stage, 检查 LanYing_MV 角色的动画驱动方式 + ABP_Post 结构"""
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
    print("[MVDiag6] %s" % msg)


def main():
    if not unreal.EditorLevelLibrary.load_level("/Game/Maps/MV_Stage"):
        log("load MV_Stage failed")
        return
    actors = unreal.GameplayStatics.get_all_actors_of_class(
        unreal.EditorLevelLibrary.get_editor_world(), unreal.Actor)
    labels = [a.get_actor_label() for a in actors]
    log("actors(%d): %s" % (len(labels), labels[:25]))

    target = next((a for a in actors if "LanYing" in a.get_actor_label()), None)
    if not target:
        log("NO LanYing actor in map")
    else:
        log("actor=%s class=%s" % (target.get_actor_label(), target.get_class().get_name()))
        for comp in target.get_components_by_class(unreal.SkeletalMeshComponent):
            mode = comp.get_editor_property("animation_mode")
            inst = comp.get_anim_instance()
            cls = comp.get_editor_property("anim_class")
            log("comp=%s anim_mode=%s anim_class=%s instance=%s" % (
                comp.get_name(), mode, cls.get_name() if cls else None,
                inst.get_class().get_name() if inst else None))
            pd = comp.get_editor_property("animation_data")
            try:
                log("  anim_to_play=%s" % (pd.get_editor_property("anim_to_play").get_name() if pd.get_editor_property("anim_to_play") else None))
            except Exception as e:
                log("  anim_data err: %s" % e)

    # ABP_Post 结构（资产注册表 tags）
    abp = unreal.EditorAssetLibrary.load_asset("/Game/Character/LanYing/Rig/ABP_Post_LanYing")
    if abp:
        log("ABP parent=%s" % abp.get_editor_property("parent_class").get_name())
        tags = unreal.AssetRegistryHelpers.get_asset_registry().get_asset_by_object_path("/Game/Character/LanYing/Rig/ABP_Post_LanYing.ABP_Post_LanYing").get_tags() if False else None
    da = unreal.EditorAssetLibrary.load_asset("/Game/Character/LanYing/Rig/DA_MMD_LanYing")
    if da:
        log("DA_MMD class=%s" % da.get_class().get_name())
        for prop in ("vmd_path", "model_path", "motion", "anim", "source", "vmd"):
            try:
                v = da.get_editor_property(prop)
                if v:
                    log("  DA.%s=%s" % (prop, v))
            except Exception:
                pass


main()
from mv_log import report_path
with open(report_path("MVDiag_result.txt"), "w", encoding="utf-8") as f:
    f.write("\n".join(REPORT))
print("[MVDiag6] done")

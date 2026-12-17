# -*- coding: utf-8 -*-
"""批量角色动画绑定

规则（参考 /Game/Levels 的 SandboxCharacter：可直接拖入关卡的 Character BP）：
  * 每个 SkeletalMesh -> 一个 Character BP (Mesh + 动画)
  * 有匹配骨架的 AnimBlueprint  -> anim_class = ABP（真正的动画蓝图绑定）
  * 没有 ABP 但有同骨架 AnimSequence -> AnimationSingleNode + 循环动画
  * 两者都没有 -> 跳过并写进报告

骨架索引全部走 AssetRegistry 标签，避免一次性加载上万动画把编辑器撑爆。

用法：
  UnrealEditor-Cmd.exe <uproject> -run=pythonscript -script="<本文件>" -stdout -unattended -nosplash -nullrhi
报告：Saved/MV/Log/<日期>/s04_anim/character_bind_report.txt
"""
import os
import re
import sys
import traceback

import unreal
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # -> Scripts/MV
TARGET_FOLDERS = (
    "/Game/Character/",
    "/Game/Characters/",
    "/Game/MetaHumans/",
    "/Game/Animations/QS_MM_Sample/Demo/Characters/MetaHumans/",
)
import mv_log

rows = []


def log(msg):
    rows.append(str(msg))
    unreal.log_warning("[bind] " + str(msg))


def registry_datas(class_name):
    ar = unreal.AssetRegistryHelpers.get_asset_registry()
    for arg in (unreal.TopLevelAssetPath("/Script/Engine", class_name),
                "/Script/Engine." + class_name, class_name):
        try:
            return list(ar.get_assets_by_class(arg, True))
        except Exception as e:
            log("REGISTRY_TRY %s %s: %s" % (class_name, type(arg).__name__, str(e)[:100]))
    return []


def path_of(obj):
    return obj.get_path_name().split(".")[0] if obj else None


def skel_tag(data, tag_name):
    try:
        value = str(data.get_tag_value(unreal.Name(tag_name)))
    except Exception:
        return None
    match = re.search(r"/Game/[^']+", value)
    return match.group(0).split(".")[0] if match else None


def choose_abp(candidates, mesh_folder):
    def key(p):
        n = p.rsplit("/", 1)[-1].lower()
        score = 0
        if any(bad in n for bad in ("postprocess", "hair", "preview", "_face_", "physics")):
            score += 100
        if any(good in n for good in ("3rdperson", "gameplay", "thirdperson", "demo", "idle")):
            score -= 10
        if "/examplecontent/" in p.lower() or not n.startswith("abp"):
            score += 50
        if p.startswith(mesh_folder):
            score -= 5
        return (score, len(n), p)
    return min(candidates, key=key)


def choose_anim(candidates, mesh_folder):
    def key(p):
        n = p.rsplit("/", 1)[-1].lower()
        score = 0
        if "idle" in n:
            score -= 20
        elif "loop" in n:
            score -= 10
        elif "walk" in n:
            score -= 3
        if any(bad in n for bad in ("preview", "_face", "expression")):
            score += 10
        if p.startswith(mesh_folder):
            score -= 5
        return (score, len(n), p)
    return min(candidates, key=key)


def set_single_node(comp, anim):
    data = comp.get_editor_property("animation_data")
    for name in ("anim_to_play", "animation"):
        try:
            data.set_editor_property(name, anim)
            break
        except Exception:
            continue
    else:
        raise RuntimeError("animation_data 没有 anim_to_play 字段")
    for name in ("looping", "b_looping"):
        try:
            data.set_editor_property(name, True)
            break
        except Exception:
            continue
    for name in ("playing", "b_playing"):
        try:
            data.set_editor_property(name, True)
            break
        except Exception:
            continue
    comp.set_editor_property("animation_data", data)
    for name in ("ANIMATION_SINGLE_NODE", "AnimationSingleNode"):
        mode = getattr(unreal.AnimationMode, name, None)
        if mode is not None:
            comp.set_editor_property("animation_mode", mode)
            return
    comp.set_editor_property("animation_mode", 1)  # EAnimationMode::AnimationSingleNode


def bind_mesh(mesh_path, skel_to_abp, skel_to_anim):
    mesh = unreal.load_asset(mesh_path)
    if not mesh:
        return "MESH_LOAD_FAIL", None
    skeleton = mesh.get_editor_property("skeleton")
    if not skeleton:
        return "NO_SKELETON", None
    skel_path = path_of(skeleton)
    abps = skel_to_abp.get(skel_path, [])
    anims = skel_to_anim.get(skel_path, [])
    if not abps and not anims:
        return "NO_ANIM_ASSET", None

    mesh_folder, mesh_name = mesh_path.rsplit("/", 1)
    bp_name = "BP_" + mesh_name + "_Anim"
    bp_path = mesh_folder + "/" + bp_name
    try:
        if unreal.EditorAssetLibrary.does_asset_exist(bp_path):
            bp = unreal.load_asset(bp_path)
        else:
            factory = unreal.BlueprintFactory()
            factory.set_editor_property("parent_class", unreal.Character)
            bp = unreal.AssetToolsHelpers.get_asset_tools().create_asset(
                bp_name, mesh_folder, unreal.Blueprint, factory)
            if bp is None:
                return "BP_CREATE_FAIL", None
        unreal.BlueprintEditorLibrary.compile_blueprint(bp)
        comp = unreal.get_default_object(bp.generated_class()).get_editor_property("mesh")
        comp.set_editor_property("skeletal_mesh_asset", mesh)
        if abps:
            abp = unreal.load_asset(choose_abp(abps, mesh_folder))
            comp.set_editor_property("anim_class", abp.generated_class())
            bound = "ABP:" + path_of(abp)
        else:
            anim = unreal.load_asset(choose_anim(anims, mesh_folder))
            set_single_node(comp, anim)
            try:
                comp.set_editor_property("anim_class", None)  # single-node 不需要 ABP
            except Exception:
                pass
            bound = "ANIM:" + path_of(anim)
        unreal.BlueprintEditorLibrary.compile_blueprint(bp)
        unreal.EditorAssetLibrary.save_loaded_asset(bp, False)
        return "OK", bound + " -> " + bp_path
    except Exception as e:
        return "BP_FAIL:" + str(e).replace("\n", " ")[:200], None


def main():
    report = mv_log.report_path("character_bind_report.txt", stage="s04_anim")
    log("START")
    mesh_datas = registry_datas("SkeletalMesh")
    abp_datas = registry_datas("AnimBlueprint")
    anim_datas = registry_datas("AnimSequence")
    mesh_paths = sorted(set(str(d.package_name) for d in mesh_datas
                            if any(str(d.package_name).startswith(f) for f in TARGET_FOLDERS)))
    log("INVENTORY meshes=%d animBPs=%d animSeqs=%d" % (len(mesh_paths), len(abp_datas), len(anim_datas)))

    # post-process / hair / preview ABP 不能当主 AnimClass，过滤掉避免"假绑定"。
    # ABP_Idle 编译失败（失效的 Customizable Object Instance 类型转换），挂在它上面的
    # 角色实际不播动画 —— 排除后走 SingleNode 循环动画兜底。
    bad_abp = re.compile(r"(?i)(postprocess|post_|_post|hair|preview|kawaii|physics|^abp_idle$)")
    skel_to_abp = {}
    for d in abp_datas:
        if bad_abp.search(str(d.asset_name)):
            continue
        skel = skel_tag(d, "TargetSkeleton")
        if skel:
            skel_to_abp.setdefault(skel, []).append(str(d.package_name))
    # PoseAsset 是静态姿势，不能当循环动画用
    skel_to_anim = {}
    for d in anim_datas:
        p = str(d.package_name)
        n = p.rsplit("/", 1)[-1].lower()
        if ("/poseassets/" in p.lower() or "/poses/" in p.lower()
                or any(bad in n for bad in ("pose", "calf_", "bindpose"))):
            continue
        skel = skel_tag(d, "Skeleton")
        if skel:
            skel_to_anim.setdefault(skel, []).append(p)
    log("SKELETONS abp=%d anim=%d" % (len(skel_to_abp), len(skel_to_anim)))

    counts = {}
    for i, p in enumerate(mesh_paths):
        try:
            status, detail = bind_mesh(p, skel_to_abp, skel_to_anim)
        except Exception:
            status = "ERROR:" + traceback.format_exc().replace("\n", " ")[:200]
            detail = None
        key = status.split(":")[0]
        counts[key] = counts.get(key, 0) + 1
        log("%s\t%s\t%s" % (status, p, detail or ""))
        if (i + 1) % 25 == 0 and hasattr(unreal.SystemLibrary, "collect_garbage"):
            unreal.SystemLibrary.collect_garbage()
    log("SUMMARY " + repr(sorted(counts.items())) + " TOTAL=" + str(len(mesh_paths)))
    log("DONE")

    os.makedirs(os.path.dirname(report), exist_ok=True)
    with open(report, "w", encoding="utf-8") as f:
        f.write("\n".join(rows))
    unreal.log_warning("[bind] REPORT " + report)


if __name__ == "__main__":
    main()

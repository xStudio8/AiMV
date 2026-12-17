# -*- coding: utf-8 -*-
r"""T8 Lookdev 验收关卡：统一光照下 Paragon 原材质 vs 新 PBR 材质并排对比。

关卡：/Game/Maps/LV_Character_Lookdev
左：Wukong 原始材质（只读）；右：同网格用 /Game/Materials/Instances/Wukong 的 MI 覆盖。
覆盖规则：槽位材质名直接命中的新 MI 优先；未命中的按部件关键字回退到 Preset/Master。
重复执行会清掉旧关卡 Actor 再重建，不会改动任何 Paragon 原资产。

运行（编辑器内）：
    exec(open(r'<MV>/workflow/s02_model/ue_material/ue_lookdev_build.py', encoding='utf-8').read())
"""
import json
import os
import unreal

LEVEL = "/Game/Maps/LV_Character_Lookdev"
MESH = "/Game/ParagonSunWukong/Characters/Heroes/Wukong/Meshes/Wukong"
INST = "/Game/Materials/Instances/Wukong"
RESULT = r"C:\Users\Admin\AppData\Local\Temp\opencode\lookdev_result.json"

# 槽位关键字 → 回退材质（新体系）。按出现顺序取第一条命中。
FALLBACK = [
    ("face", "Instances/Lookdev/MI_Lookdev_Face"),
    ("hair", "Master/M_Character_Hair"),
    ("simhair", "Master/M_Character_Hair"),
    ("eye", "Master/M_Character_Eye"),
    ("eyelash", "Master/M_Character_Eye"),
    ("tearduct", "Master/M_Character_Eye"),
    ("tearline", "Master/M_Character_Eye"),
    ("eyeshadow", "Master/M_Character_Eye"),
    ("mouth", "Master/M_Character_Skin"),
    ("weapon", "Presets/MI_Preset_Metal"),
    ("staff", "Presets/MI_Preset_Metal"),
    ("armor", "Presets/MI_Preset_Metal"),
    ("", "Presets/MI_Preset_Leather"),
]


def log(m):
    unreal.log("[LOOKDEV] " + str(m))


def fallback_for(slot_name, orig_mat_name):
    s = (slot_name + "_" + orig_mat_name).lower()
    for key, rel in FALLBACK:
        if not key or key in s:
            return "/Game/Materials/" + rel
    return "/Game/Materials/Presets/MI_Preset_Leather"


def make_face_mi():
    """从 Paragon Face 母材质只读拷贴图，建一个 Skin 实例供 Lookdev 用。"""
    eal = unreal.EditorAssetLibrary
    mel = unreal.MaterialEditingLibrary
    out_dir = "/Game/Materials/Instances/Lookdev"
    path = out_dir + "/MI_Lookdev_Face"
    parent = eal.load_asset("/Game/Materials/Master/M_Character_Skin")
    src = eal.load_asset("/Game/ParagonSunWukong/Characters/Heroes/Wukong/Materials/M_Wukong_Face")
    if parent is None or src is None:
        log("WARN face MI source/parent missing")
        return None
    mi = eal.load_asset(path)
    if mi is None:
        eal.make_directory(out_dir)
        mi = unreal.AssetToolsHelpers.get_asset_tools().create_asset(
            "MI_Lookdev_Face", out_dir, unreal.MaterialInstanceConstant,
            unreal.MaterialInstanceConstantFactoryNew())
        mel.set_material_instance_parent(mi, parent)
    for old, new in (("Diffuse", "BaseColor"), ("Normal", "Normal"), ("Mask", "Masks")):
        try:
            tex = mel.get_material_instance_texture_parameter_value(src, old)
            if tex:
                mel.set_material_instance_texture_parameter_value(mi, new, tex)
        except Exception as e:
            log("WARN face tex %s: %s" % (old, e))
    mel.update_material_instance(mi)
    eal.save_loaded_asset(mi)
    return mi


def ensure_level():
    eal = unreal.EditorAssetLibrary
    if eal.does_asset_exist(LEVEL):
        world = unreal.EditorLevelLibrary.get_editor_world()
        if world and LEVEL.split("/")[-1] in world.get_path_name():
            for a in unreal.EditorLevelLibrary.get_all_level_actors():
                unreal.EditorLevelLibrary.destroy_actor(a)
        else:
            unreal.EditorLevelLibrary.load_level(LEVEL)
            for a in unreal.EditorLevelLibrary.get_all_level_actors():
                unreal.EditorLevelLibrary.destroy_actor(a)
    else:
        unreal.EditorLevelLibrary.new_level(LEVEL)
    unreal.EditorAssetLibrary.save_asset(LEVEL)
    log("level ready: " + LEVEL)


def setup_light():
    sun = unreal.EditorLevelLibrary.spawn_actor_from_class(
        unreal.DirectionalLight, unreal.Vector(0, 0, 400))
    sun.set_actor_label("Lookdev_KeyLight")
    c = sun.get_component_by_class(unreal.DirectionalLightComponent)
    if c:
        c.set_editor_property("intensity", 6.0)
        c.set_editor_property("cast_shadows", True)
    sky = unreal.EditorLevelLibrary.spawn_actor_from_class(
        unreal.SkyLight, unreal.Vector(0, 0, 500))
    sky.set_actor_label("Lookdev_SkyLight")
    sc = sky.get_component_by_class(unreal.SkyLightComponent)
    if sc:
        sc.set_editor_property("intensity", 1.2)
    return sun, sky


def material_for_slot(slot_name, orig_mat, available):
    """先按原材质名直接命中 MI_Wukong_*；否则按部件关键字回退。"""
    orig = orig_mat.get_name() if orig_mat else ""
    stem = orig
    for pre in ("MI_", "M_"):
        if stem.startswith(pre):
            stem = stem[len(pre):]
            break
    direct = "MI_" + stem
    if direct in available:
        return INST + "/" + direct, "direct"
    return fallback_for(slot_name, orig), "fallback"


def spawn_character(mesh, x, label, overrides=None):
    a = unreal.EditorLevelLibrary.spawn_actor_from_class(
        unreal.SkeletalMeshActor, unreal.Vector(x, 0, 0))
    a.set_actor_label(label)
    comp = a.skeletal_mesh_component
    comp.set_skeletal_mesh(mesh)
    applied = []
    if overrides:
        for i, mat in enumerate(overrides):
            if mat:
                comp.set_material(i, mat)
                applied.append(mat.get_path_name())
    return a, applied


def main():
    eal = unreal.EditorAssetLibrary
    mel = unreal.MaterialEditingLibrary
    mesh = eal.load_asset(MESH)
    if mesh is None:
        raise RuntimeError("mesh missing: " + MESH)

    make_face_mi()
    available = set(str(a).split("/")[-1].split(".")[0]
                    for a in eal.list_assets(INST, recursive=False))
    slots = mesh.get_editor_property("materials")
    orig_mats = [sm.get_editor_property("material_interface") for sm in slots]

    ensure_level()
    setup_light()

    # 左：原材质，只读参考
    spawn_character(mesh, -180.0, "Wukong_Original_Paragon")

    # 右：新 PBR 材质覆盖
    overrides = []
    mapping = []
    for i, sm in enumerate(slots):
        slot = str(sm.get_editor_property("material_slot_name"))
        path, how = material_for_slot(slot, orig_mats[i], available)
        mat = eal.load_asset(path)
        overrides.append(mat)
        mapping.append({"slot": slot, "original": orig_mats[i].get_path_name() if orig_mats[i] else None,
                        "new": path, "how": how, "loaded": mat is not None})
    spawn_character(mesh, 180.0, "Wukong_PBR_New", overrides)

    unreal.EditorLevelLibrary.save_current_level()
    eal.save_asset(LEVEL)

    # 验证：MPC 的 4 个参数被 MF_Character_Global 引用（所有母材质共用该函数）
    mpc = eal.load_asset("/Game/Materials/Collections/MPC_Character_Global")
    params = list(mpc.get_editor_property("scalar_parameters")) if mpc else []
    gf = eal.load_asset("/Game/Materials/Functions/MF_Character_Global")
    gexpr = mel.get_material_function_expressions(gf) if gf else []
    refs = sum(1 for e in gexpr
               if isinstance(e, unreal.MaterialExpressionCollectionParameter)
               and e.get_editor_property("collection") == mpc)

    out = {
        "level": LEVEL,
        "mesh": MESH,
        "slots": len(slots),
        "mapping": mapping,
        "mpc_params": [str(p.get_editor_property("parameter_name")) for p in params],
        "mpc_refs_in_global": refs,
        "actors": [a.get_actor_label() for a in unreal.EditorLevelLibrary.get_all_level_actors()],
    }
    with open(RESULT, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2, ensure_ascii=False, default=str)
    log("saved %s; mpc_refs=%d; result=%s" % (LEVEL, refs, RESULT))


main()

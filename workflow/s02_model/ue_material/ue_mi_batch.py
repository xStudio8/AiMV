# -*- coding: utf-8 -*-
r"""角色 MI 批量生成：只读 Paragon 源材质实例，写入 /Game/Materials/Instances/<角色>/。

两步执行（对应开发方案 T7）：
  1) PBR_MODE=dump：打印源 MI 的参数名，按结果填写 TEX_MAP。
  2) PBR_MODE=build：按 PARENT_RULES 选父级，拷贴图/标量/向量，已存在则跳过（幂等）。
用法：
  UnrealEditor-Cmd.exe VirtualStudio.uproject -run=pythonscript -script=<本文件> -NullRHI
环境变量：PBR_SRC（源目录）、PBR_CHAR（角色名）、PBR_MODE（dump|build）。
"""
import os

import unreal

mel = unreal.MaterialEditingLibrary
eal = unreal.EditorAssetLibrary

SRC = os.environ.get("PBR_SRC", "/Game/ParagonSunWukong")
CHAR = os.environ.get("PBR_CHAR", "Wukong")
MODE = os.environ.get("PBR_MODE", "dump").lower()
OUT = "/Game/Materials/Instances/" + CHAR

# 部件关键字 → 父级（第一条命中生效）
PARENT_RULES = [
    ("eye", "Master/M_Character_Eye"),
    ("hair", "Master/M_Character_Hair"),
    ("skin", "Master/M_Character_Skin"),
    ("face", "Master/M_Character_Skin"),
    ("glass", "Master/M_Character_Translucent"),
    ("", "Presets/MI_Preset_Metal"),
]

# 源参数名 -> 新母材质参数名。dump 之后按实际贴图命名补齐。
TEX_MAP = {
    # Paragon 通用身体/盔甲
    "Diffuse": "BaseColor",
    "BaseColor": "BaseColor",
    "RGBAO Texture": "Masks",
    "RGBAO": "Masks",
    "Masks": "Masks",
    "Mask": "Masks",
    "Normal": "Normal",
    "NormalTex": "Normal",
    "NormalMap": "Normal",
    # Paragon 头发（父级为 Hair 时生效）
    "Root": "Color",
}
SCALAR_MAP = {"Roughness": "Roughness", "Metallic": "Metallic_Mult",
              "Specular": "Specular", "Opacity": "Opacity", "Scatter": "Scatter"}
VECTOR_MAP = {"BaseColor_Tint": "BaseColor_Tint", "BaseColortint": "BaseColor_Tint",
              "Tint": "BaseColor_Tint", "RootColor": "Root_Color", "TipColor": "Tip_Color",
              "IrisColor": "Iris_Color", "ScleraColor": "Sclera_Color"}


def log(m):
    unreal.log("[MI] " + str(m))


def source_instances():
    out = []
    for path in eal.list_assets(SRC, recursive=True):
        a = eal.load_asset(path)
        if not isinstance(a, unreal.MaterialInstanceConstant):
            continue
        if "/characters/" not in path.lower() or "/fx/" in path.lower():
            continue
        out.append((path, a))
    return out


def parent_for(name):
    low = name.lower()
    for key, rel in PARENT_RULES:
        if not key or key in low:
            return "/Game/Materials/" + rel
    return "/Game/Materials/Presets/MI_Preset_Metal"


def target_name(src_name):
    prefix = "MI_" + CHAR + "_"
    if src_name.startswith("MI_" + CHAR + "_") or src_name.startswith("M_" + CHAR + "_"):
        return prefix + src_name.split("_", 2)[2]
    if src_name.startswith("MI_"):
        return prefix + src_name[3:]
    if src_name.startswith("M_"):
        return prefix + src_name[2:]
    return prefix + src_name


def dump():
    for path, src in source_instances():
        log("%s -> %s | tex=%s | scalar=%s | vec=%s" % (
            src.get_name(), target_name(src.get_name()),
            list(mel.get_texture_parameter_names(src)),
            list(mel.get_scalar_parameter_names(src)),
            list(mel.get_vector_parameter_names(src))))


def build():
    eal.make_directory(OUT)
    made = skipped = 0
    for path, src in source_instances():
        new_name = target_name(src.get_name())
        dst_path = OUT + "/" + new_name
        if eal.does_asset_exist(dst_path):
            skipped += 1
            continue
        parent = eal.load_asset(parent_for(src.get_name()))
        if parent is None:
            log("SKIP parent missing for " + src.get_name())
            continue
        dst = unreal.AssetToolsHelpers.get_asset_tools().create_asset(
            new_name, OUT, unreal.MaterialInstanceConstant,
            unreal.MaterialInstanceConstantFactoryNew())
        mel.set_material_instance_parent(dst, parent)

        for old in mel.get_texture_parameter_names(src):
            new = TEX_MAP.get(str(old))
            if new:
                tex = mel.get_material_instance_texture_parameter_value(src, old)
                if tex:
                    mel.set_material_instance_texture_parameter_value(dst, new, tex)
        for old in mel.get_scalar_parameter_names(src):
            new = SCALAR_MAP.get(str(old))
            if new:
                mel.set_material_instance_scalar_parameter_value(
                    dst, new, mel.get_material_instance_scalar_parameter_value(src, old))
        for old in mel.get_vector_parameter_names(src):
            new = VECTOR_MAP.get(str(old))
            if new:
                mel.set_material_instance_vector_parameter_value(
                    dst, new, mel.get_material_instance_vector_parameter_value(src, old))
        mel.update_material_instance(dst)
        eal.save_loaded_asset(dst)
        made += 1
        log("CREATE %s <- %s (parent=%s)" % (dst_path, path, parent.get_name()))
    log("DONE made=%d skipped=%d" % (made, skipped))


if MODE == "dump":
    dump()
elif MODE == "build":
    build()
else:
    log("unknown PBR_MODE=%s (use dump|build)" % MODE)

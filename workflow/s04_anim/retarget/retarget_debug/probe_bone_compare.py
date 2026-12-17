# -*- coding: utf-8 -*-
"""只读探针 v3: 判断侠客行-all 是否需要重定向
判据1: M2U 动画的 Skeleton 资产是否就是 VRM4U 网格的 Skeleton (同资产则零成本直接播)
判据2: 若骨架不同, 用临时 SkeletalMeshComponent 枚举两侧网格骨骼名做集合比对
"""
import io
import os

import unreal

OUT = os.path.join(unreal.Paths.convert_relative_path_to_full(
    unreal.Paths.project_saved_dir()), "probe_bone_compare_result.txt")
lines = []

ANIMS = ["/Game/MV/Motions/侠客行/侠客行-all", "/Game/MV/Motions/侠客行/侠客行"]
TARGET_MESH = "/Game/Character/LanRuo/lanruo_Apose"
SOURCE_MESH = None  # M2U 源网格未知, 自动从动画骨架反查


def p(s):
    lines.append(str(s))
    print("[BoneCmp] %s" % s)


def load(path):
    return unreal.EditorAssetLibrary.load_asset(path) if path else None


def enumerate_bones(mesh):
    """用临时组件枚举骨骼名 (不依赖编辑器库模块)"""
    world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
    comp = unreal.new_object(unreal.SkeletalMeshComponent, outer=world)
    comp.set_skeletal_mesh_asset(mesh)
    names = []
    i = 0
    while True:
        name = comp.get_bone_name(i)
        if name is None or name == "None" or str(name) == "None":
            break
        names.append(str(name))
        i += 1
        if i > 1024:
            break
    return names


def main():
    for path in ANIMS:
        anim = load(path)
        if not anim:
            p("%s: 未找到" % path)
            continue
        skel = anim.get_editor_property("skeleton") if hasattr(anim, "get_editor_property") else None
        try:
            skel = anim.get_editor_property("skeleton")
        except Exception:
            skel = getattr(anim, "skeleton", None)
        p("=" * 60)
        p("ANIM: %s" % path)
        p("  动画的 Skeleton: %s" % (skel.get_path_name() if skel else "未知"))

    target = load(TARGET_MESH)
    if target:
        tskel = target.get_editor_property("skeleton")
        p("=" * 60)
        p("TARGET: %s" % TARGET_MESH)
        p("  网格的 Skeleton: %s" % (tskel.get_path_name() if tskel else "未知"))

        if skel is not None and tskel is not None:
            same = skel.get_path_name() == tskel.get_path_name()
            p("  骨架资产一致: %s" % same)
            if not same:
                p("  --- 骨骼名集合比对 (临时组件枚举) ---")
                tbones = set(enumerate_bones(target))
                p("  目标网格骨骼数: %d" % len(tbones))
                for path in ANIMS:
                    a = load(path)
                    askel = a.get_editor_property("skeleton")
                    # 反查骨架对应的网格: 用骨架名找同目录网格失败则跳过
                    p("  %s: 骨架=%s" % (path, askel.get_path_name() if askel else "未知"))
    p("done")
    with io.open(OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


main()

# -*- coding: utf-8 -*-
"""把 handoff manifest 导入 UE：模型、骨架断言、动作与贴图，返回资产路径表。

模块功能：只读 manifest 里的路径，导入后逐项确认资产存在；不推导、不猜名字。
"""
import os

import unreal


def _import_asset(path, dest, label="资产"):
    if not os.path.exists(path):
        raise RuntimeError("%s 不存在: %s" % (label, path))
    task = unreal.AssetImportTask()
    task.set_editor_property("filename", path)
    task.set_editor_property("destination_path", dest)
    task.set_editor_property("automated", True)
    task.set_editor_property("replace_existing", True)
    task.set_editor_property("save", True)
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    return [str(p) for p in (task.get_editor_property("imported_object_paths") or [])]


def _import_fbx(fbx, dest):
    return _import_asset(fbx, dest, "FBX")


def _import_anim_fbx(fbx, dest, skeleton_asset=None):
    """动画 FBX 导入：5.8 上裸 AssetImportTask 的默认管线对无网格动画 FBX
    不产出 AnimSequence（Interchange「没有要导入的内容」），必须显式
    FbxImportUI（import_animations + 目标 Skeleton）。选项模式与
    workflow/s02_model/adapters/mmd/import_mmd_fbx.py 等既有生产脚本一致。
    """
    if not os.path.exists(fbx):
        raise RuntimeError("FBX 不存在: %s" % fbx)
    task = unreal.AssetImportTask()
    task.set_editor_property("filename", fbx)
    task.set_editor_property("destination_path", dest)
    task.set_editor_property("automated", True)
    task.set_editor_property("replace_existing", True)
    task.set_editor_property("save", True)
    opt = unreal.FbxImportUI()
    anim_type = next((m for m in dir(unreal.FBXImportType)
                      if "ANIM" in m.upper()), None)
    if not anim_type:
        raise RuntimeError("FBXImportType 找不到 ANIM 枚举（引擎 API 漂移）")
    opt.set_editor_property("mesh_type_to_import",
                            getattr(unreal.FBXImportType, anim_type))
    opt.set_editor_property("import_mesh", False)
    opt.set_editor_property("import_animations", True)
    opt.set_editor_property("import_materials", False)
    opt.set_editor_property("import_textures", False)
    opt.set_editor_property("automated_import_should_detect_type", False)
    if skeleton_asset:
        skel = unreal.EditorAssetLibrary.load_asset(skeleton_asset)
        if skel is None:
            raise RuntimeError("manifest 声明的 Skeleton 无法加载: %s" % skeleton_asset)
        opt.set_editor_property("skeleton", skel)
    task.set_editor_property("options", opt)
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    return [str(p) for p in (task.get_editor_property("imported_object_paths") or [])]


def _assert_skeleton(h):
    """导入后骨架名必须与 manifest 声明一致；不靠路径猜测或静默重定向。"""
    if not h.skeleton_name:
        return
    actual = ""
    if h.skeleton_asset:
        skel = unreal.EditorAssetLibrary.load_asset(h.skeleton_asset)
        if skel is not None:
            actual = str(skel.get_name())
    if actual != h.skeleton_name:
        raise RuntimeError(
            "Skeleton 名称不一致: manifest=%s (%s), UE=%s (%s)"
            % (h.skeleton_name, h.skeleton_asset or "<missing>",
               actual or "<missing>", h.skeleton_asset or "<missing>"))


def import_handoff(h):
    mesh_dir = h.mesh_asset.rsplit("/", 1)[0]
    if not unreal.EditorAssetLibrary.does_asset_exist(h.mesh_asset):
        if not _import_fbx(h.mesh_fbx, mesh_dir):
            raise RuntimeError("模型导入失败: %s" % h.mesh_fbx)
        if not unreal.EditorAssetLibrary.does_asset_exist(h.mesh_asset):
            raise RuntimeError("导入后模型资产不存在: %s" % h.mesh_asset)
    _assert_skeleton(h)
    anim_dir = mesh_dir + "/Motions"
    anims = {}
    for action_id, source in h.anim_fbx_by_id.items():
        if str(source).startswith("/Game/"):
            asset = source
            if not unreal.EditorAssetLibrary.does_asset_exist(asset):
                raise RuntimeError("handoff 声明的动画资产不存在: %s" % asset)
        else:
            asset = "%s/%s" % (
                anim_dir, os.path.splitext(os.path.basename(source))[0])
            if not unreal.EditorAssetLibrary.does_asset_exist(asset):
                if not _import_anim_fbx(source, anim_dir, h.skeleton_asset):
                    raise RuntimeError("动画导入失败: %s" % source)
        anims[action_id] = asset

    tex_dir = mesh_dir + "/Textures"
    textures = {}
    for tex in h.textures:
        name = os.path.splitext(os.path.basename(tex))[0]
        asset = "%s/%s" % (tex_dir, name)
        if not unreal.EditorAssetLibrary.does_asset_exist(asset):
            _import_asset(tex, tex_dir, "贴图")
        textures[name] = asset
    return {
        "mesh": h.mesh_asset,
        "skeleton": h.skeleton_asset,
        "anims": anims,
        "textures": textures,
    }

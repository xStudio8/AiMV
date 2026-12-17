# -*- coding: utf-8 -*-
"""s02 角色与道具: 贴图 / FBX 导入 (owner: setup_mv_project.py)。"""
import os
import sys

_SETUP = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _SETUP not in sys.path:
    sys.path.insert(0, _SETUP)

import unreal  # noqa: E402

from workflow._runner.ue_helpers import log  # noqa: E402


PROJECT_CONTENT = unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_content_dir())

# LanYing 导入较慢(62MB FBX), 用环境变量控制: MV_IMPORT_FBX=1 时才导入
IMPORT_FBX = os.environ.get("MV_IMPORT_FBX", "0") == "1"


FBX_PATH = os.path.join(PROJECT_CONTENT, "Character", "LanYing", "LanYing.fbx")

TEX_DIR = os.path.join(PROJECT_CONTENT, "Character", "LanYing", "Texture")

TEX_DST = "/Game/MV/Characters/LanYing/Textures"

FBX_DST = "/Game/MV/Characters/LanYing"


def import_textures():
    if not os.path.isdir(TEX_DIR):
        log("texture dir missing, skip")
        return True
    files = [os.path.join(TEX_DIR, f) for f in sorted(os.listdir(TEX_DIR))
             if f.lower().endswith((".png", ".jpg", ".tga"))]
    if not files:
        log("no texture files found")
        return True
    existing = [f for f in files
                if unreal.EditorAssetLibrary.does_asset_exist(
                    TEX_DST + "/" + os.path.splitext(os.path.basename(f))[0])]
    if len(existing) == len(files):
        log("textures already imported (%d), skip" % len(files))
        return True
    tasks = []
    for f in files:
        t = unreal.AssetImportTask()
        t.set_editor_property("filename", f)
        t.set_editor_property("destination_path", TEX_DST)
        t.set_editor_property("automated", True)
        t.set_editor_property("save", True)
        tasks.append(t)
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks(tasks)
    log("imported %d textures -> %s" % (len(files), TEX_DST))
    return True


def import_fbx():
    if not IMPORT_FBX:
        log("IMPORT_FBX not enabled, skip (单独跑: MV_IMPORT_FBX=1)")
        return True
    if not os.path.isfile(FBX_PATH):
        log("FBX not found at %s, skip" % FBX_PATH)
        return True
    sm_path = FBX_DST + "/LanYing"
    if unreal.EditorAssetLibrary.does_asset_exist(sm_path):
        log("LanYing SkeletalMesh already imported, skip")
        return True
    t = unreal.AssetImportTask()
    t.set_editor_property("filename", FBX_PATH)
    t.set_editor_property("destination_path", FBX_DST)
    t.set_editor_property("automated", True)
    t.set_editor_property("save", True)
    t.set_editor_property("replace_existing", False)
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([t])
    imported = []
    for a in unreal.AssetRegistryHelpers.get_asset_registry().get_assets_by_path(FBX_DST, recursive=True):
        imported.append(str(a.asset_name))
    log("FBX import done, assets: %s" % ", ".join(imported[:20]))
    return True

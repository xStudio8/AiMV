# -*- coding: utf-8 -*-
r"""第2步：导入即套模板——导入模型后自动按 PBR/NPR 规则指派材质实例。

用法（UE GUI Python 控制台 或 命令行）：
  # 单个文件导入并指派
  IMPORTS=[r"D:\path\to\model.fbx"]; DEST="/Game/MV/Characters"; python exec(open(...).read())

  # 通过环境变量批量（无头）
  set MA_IMPORT_DIR=D:\Assets\models
  set MA_DEST=/Game/MV/Characters

原理：AssetImportTask 导入 → 拿 imported_object_paths → 调 material_auto_assign.assign_to_assets
"""
import os
import sys
import unreal

try:
    _ACOM = os.path.dirname(os.path.abspath(__file__))
except NameError:  # ExecCmds py exec(open(...)) 场景无 __file__
    _ACOM = os.environ.get("MV_ACOM_DIR", "")
if _ACOM:
    sys.path.insert(0, _ACOM)
import material_auto_assign as ma

MARKER = '===ACOM_IA==='
def log(s): print(MARKER + ' ' + str(s))


def import_one(src, dest, auto_assign=True):
    """导入单个文件，返回导入的资产路径列表。"""
    task = unreal.AssetImportTask()
    task.set_editor_property('filename', src)
    task.set_editor_property('destination_path', dest)
    task.set_editor_property('automated', True)
    task.set_editor_property('replace_existing', True)
    task.set_editor_property('save', True)
    # 不指定 factory —— 让 UE 按扩展名自动选（FBX/OBJ/glTF）
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    paths = [str(p) for p in task.get_editor_property('imported_object_paths')]
    log('imported %s -> %s' % (os.path.basename(src), paths))
    if auto_assign and paths:
        mesh_paths = []
        for p in paths:
            ad = unreal.EditorAssetLibrary.load_asset(p.split('.')[0])
            if ad and isinstance(ad, (unreal.StaticMesh, unreal.SkeletalMesh)):
                mesh_paths.append(p.split('.')[0])
        if mesh_paths:
            ma.assign_to_assets(mesh_paths)
    return paths


def main():
    src_dir = os.environ.get('MA_IMPORT_DIR', '')
    dest = os.environ.get('MA_DEST', '/Game/MV/Characters')
    gui_list = None
    try:
        gui_list = IMPORTS  # noqa: F821  GUI 控制台注入的全局变量
    except NameError:
        pass

    if gui_list:
        files = list(gui_list)
    elif src_dir and os.path.isdir(src_dir):
        files = [os.path.join(src_dir, f) for f in os.listdir(src_dir)
                 if f.lower().endswith(('.fbx', '.obj', '.gltf', '.blend'))]
    else:
        log('无输入。设置 MA_IMPORT_DIR 或注入 IMPORTS 列表')
        return

    log('导入并指派: %d 文件 -> %s' % (len(files), dest))
    for f in files:
        try:
            import_one(f, dest)
        except Exception as e:
            log('FAIL %s: %s' % (os.path.basename(f), str(e)[:100]))
    log('DONE')


main()

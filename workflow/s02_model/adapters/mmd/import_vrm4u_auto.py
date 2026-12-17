# -*- coding: utf-8 -*-
"""VRM4U 一键自动化导入 (通用, 环境变量传参):
  VRM_SRC  = PMX/VRM 源文件绝对路径
  VRM_DEST = 目标包路径 (/Game/...)
流程: 导入(force_original_bone_name) → 骨名探测 → 落盘 → 报告 _vrm4u_auto_out.txt
"""
import io
import os
import unreal

# 目录重组: 自举上级目录进 sys.path (mv_log/mv_common 仍在 MV 根)
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))))))


SRC = os.environ.get("VRM_SRC") or os.path.join(
    _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.dirname(
        _os.path.dirname(_os.path.abspath(__file__))))), ".."),
    "Assets", "mmd", "pmx", "LanRuo", "lanruo_Apose.pmx")  # <工程>/Assets/mmd/...
DEST = os.environ.get("VRM_DEST", "/Game/Characters/NPR/LanRuo")
from mv_log import report_path
OUT = os.environ.get("VRM_OUT") or report_path("_vrm4u_auto_out.txt")
MMD_BONES = ["センター", "上半身", "首", "頭",
             "左肩", "右肩", "左腕", "右腕", "左ひじ", "右ひじ", "左手首", "右手首",
             "左足", "右足", "左ひざ", "右ひざ", "左足首", "右足首", "両目"]

L = []


def p(m):
    L.append(str(m))
    try:
        unreal.log(m)
    except Exception:
        pass


def flush():
    try:
        with io.open(OUT, "w", encoding="utf-8") as f:
            f.write("\n".join(L))
    except Exception:
        pass


p("[auto] VRM4U one-click import")
p("[auto] src=%s dest=%s" % (SRC, DEST))

# 1. 导入
asset_list = None
try:
    opts = unreal.ImportOptionData()
    opts.force_original_bone_name = True   # 管线解耦契约: 舞蹈绑标准骨架(原名骨)
    opts.skip_physics = True
    opts.skip_retargeter = True
    asset_list = unreal.VrmImporterBPFunctionLibrary.import_vrm_file_with_options(SRC, DEST, opts)
    p("[import] %s" % ("OK " if asset_list else "None"))
    if asset_list:
        p("[asset_list] path=%s name=%s" % (asset_list.get_path_name(), asset_list.get_name()))
except Exception as e:
    p("[err] import exception: %r" % e)
flush()

# 2. 产物盘点 + 骨名探测
mesh = None
try:
    files = unreal.EditorAssetLibrary.list_assets(DEST, True, False)
    p("[assets] %d 个" % len(files))
    for f in sorted(files):
        a = unreal.EditorAssetLibrary.load_asset(f)
        if a and a.get_class().get_name() == "SkeletalMesh":
            mesh = a
            skel = a.get_editor_property("skeleton")
            p("  [SkeletalMesh] %s (skeleton=%s)" % (
                f.rsplit("/", 1)[-1], skel.get_path_name() if skel else None))
except Exception as e:
    p("[err] list fail: %r" % e)
flush()

if mesh:
    tmp = DEST + "/_Tmp_IKR_Probe"
    rig = None
    try:
        rig = unreal.AssetToolsHelpers.get_asset_tools().create_asset(
            "_Tmp_IKR_Probe", DEST, unreal.IKRigDefinition, None)
        ctl = unreal.IKRigController.get_controller(rig)
        ctl.set_skeletal_mesh(mesh)
        hit, miss = 0, []
        for b in MMD_BONES:
            try:
                ctl.get_ref_pose_transform_of_bone(b)
                hit += 1
            except Exception:
                miss.append(b)
        p("[bones] %d/%d hit; missing=%s" % (hit, len(MMD_BONES), miss or "无"))
    except Exception as e:
        p("[err] bone probe fail: %r" % e)
    finally:
        try:
            unreal.EditorAssetLibrary.delete_asset(tmp)
        except Exception:
            pass
    flush()

# 3. 落盘 (asset_list 的实际父目录 + DEST 都保存, 防会话退出即丢)
try:
    if asset_list:
        real_dir = "/".join(asset_list.get_path_name().split("/")[:-1])
        if unreal.EditorAssetLibrary.does_directory_exist(real_dir):
            saved = unreal.EditorAssetLibrary.save_directory(real_dir, True)
            p("[save] %s -> %s" % (real_dir, saved))
    if unreal.EditorAssetLibrary.does_directory_exist(DEST):
        saved = unreal.EditorAssetLibrary.save_directory(DEST, True)
        p("[save] %s -> %s" % (DEST, saved))
    # 盘点真实落盘产物
    root = "/".join(DEST.split("/")[:-1]) if "/Game/Characters/NPR" in DEST else "/Game"
    for f in unreal.EditorAssetLibrary.list_assets("/Game/Characters/NPR", True, False):
        a = unreal.EditorAssetLibrary.load_asset(f)
        if a and a.get_class().get_name() == "SkeletalMesh" and "lanruo" in f.lower():
            p("[saved-mesh] %s" % f)
except Exception as e:
    p("[err] save fail: %r" % e)

p("[auto] DONE")
flush()

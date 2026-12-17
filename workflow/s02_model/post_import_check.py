# -*- coding: utf-8 -*-
"""VRM4U 重导入后的一键验证+配置:
  1. 盘点新目录产物 (SkeletalMesh/ABP/骨架)
  2. MMD 关键骨名逐个探测 (标准骨架舞蹈依赖同名骨)
  3. 检查 ABP_Post 是否存在及其 Retarget Pose From Mesh 源网格
用法: 改 CONFIG 的 MODEL_DIR 后无头运行, 或命令行传参无门 (UE pythonscript 不传参), 直接改文件。
结果写 _post_import_check_out.txt
"""
import io
import unreal

# 目录重组: 自举上级目录进 sys.path (mv_log/mv_common 仍在 MV 根)
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))))


from mv_log import report_path
OUT = report_path("_post_import_check_out.txt")
MODEL_DIR = "/Game/Characters/NPR"   # VRM4U 对 PMX 无视目标参数, 产物落在根目录
MESH_FILTER = "lanruo"               # 优先选择的网格名关键字
_CONTENT = unreal.Paths.project_content_dir().replace("\\", "/").rstrip("/") + "/"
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


# 1. 产物盘点
mesh = None
try:
    files = unreal.EditorAssetLibrary.list_assets(MODEL_DIR, True, False)
    p("[assets] %s: %d 个" % (MODEL_DIR, len(files)))
    for f in sorted(files):
        a = unreal.EditorAssetLibrary.load_asset(f)
        if not a:
            continue
        cn = a.get_class().get_name()
        if cn == "SkeletalMesh":
            fname = f.rsplit("/", 1)[-1].lower()
            if MESH_FILTER in fname and (mesh is None or "apose" in fname):
                mesh = a
            p("  [SkeletalMesh] %s (skeleton=%s)" % (
                f.rsplit("/", 1)[-1], (a.get_editor_property("skeleton").get_path_name()
                                       if a.get_editor_property("skeleton") else None)))
        elif cn == "AnimBlueprint":
            p("  [AnimBP] %s" % f.rsplit("/", 1)[-1])
    if mesh:
        p("[mesh-selected] %s" % mesh.get_path_name())
except Exception as e:
    p("[err] list fail: %r" % e)

if mesh is None:
    p("[err] 目录下无 SkeletalMesh, 先完成导入")
    with io.open(OUT, "w", encoding="utf-8") as fh:
        fh.write("\n".join(L))
    raise SystemExit(1)

# 2. MMD 骨名探测 (复用 IKRig 临时资产法)
try:
    tmp = MODEL_DIR + "/_Tmp_IKR_Probe"
    rig = unreal.load_asset(tmp)
    if rig is None:
        rig = unreal.AssetToolsHelpers.get_asset_tools().create_asset(
            "_Tmp_IKR_Probe", MODEL_DIR, unreal.IKRigDefinition, None)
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
    try:
        unreal.EditorAssetLibrary.delete_asset(tmp)
    except Exception:
        pass
    if hit < len(MMD_BONES) - 2:
        p("[warn] 骨名命中率低 → 无法走 ABP_Post 同名重定向, 需改走 RTG 路线")
except Exception as e:
    p("[err] bone probe fail: %r" % e)

# 3. ABP_Post 的 Retarget Pose From Mesh 源网格检查 (文本级粗查)
try:
    for f in unreal.EditorAssetLibrary.list_assets(MODEL_DIR, True, False):
        a = unreal.EditorAssetLibrary.load_asset(f)
        if a and a.get_class().get_name() == "AnimBlueprint":
            obj_path = a.get_path_name()
            with io.open(obj_path.replace("/Game/", _CONTENT) + ".uasset", "rb") as fh:
                data = fh.read()
            has_rpfm = b"Retarget Pose From Mesh" in data or b"RetargetPoseFromMesh" in data
            has_std = b"MMD_Standard_Mesh" in data
            p("[abp] %s: RPFM节点=%s 源网格指向MMD_Standard=%s" % (
                f.rsplit("/", 1)[-1], has_rpfm, has_std))
except Exception as e:
    p("[err] abp check fail: %r" % e)

p("[check] DONE")
with io.open(OUT, "w", encoding="utf-8") as fh:
    fh.write("\n".join(L))

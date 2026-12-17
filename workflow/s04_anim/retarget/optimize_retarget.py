# -*- coding: utf-8 -*-
"""动画重定向优化 (依据 Docs/动画重定向.md):
  A. lanruo_Apose_Skeleton 挂 Compatible Skeletons (MMD_Standard_Mesh_Skeleton)
     -> Blender 网格零重定向直接播放标准骨架动画 (文档第一节场景)
  B. IKR_MMD_Standard 补脚趾链 (LeftToes/RightToes) + RTG 链映射
     -> つま先 关节不再丢 (文档第二节: 链要求"这条链从大臂到手"式的完整性)
  C. RTG Retarget Pose 校准: create_retarget_pose + auto_align_all_bones
     -> 文档: "Retarget Pose 对齐质量决定成败"
结果写 _retarget_optimize_out.txt
"""
import io
import unreal

# 目录重组: 自举上级目录进 sys.path (mv_log/mv_common 仍在 MV 根)
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))))


import mv_log
OUT = mv_log.report_path("_retarget_optimize_out.txt", stage="s04_anim")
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


BLENDER_SKEL = "/Game/Characters/NPR/LanRuo/lanruo_Apose_Skeleton"
STD_SKEL = "/Game/Characters/Rig/MMD/MMD_Standard_Mesh_Skeleton"
IKRIG = "/Game/Characters/Rig/MMD/IKR_MMD_Standard"
RTG = "/Game/Characters/Rig/MMD/RTG_Manny_To_MMD_Standard"

TOES_CHAINS = [("LeftToes", "左つま先"), ("RightToes", "右つま先")]

# ---- A. Compatible Skeletons ----
try:
    bskel = unreal.load_asset(BLENDER_SKEL)
    sskel = unreal.load_asset(STD_SKEL)
    if bskel is None or sskel is None:
        p("[A] err: skeleton load fail (%s / %s)" % (bskel, sskel))
    else:
        cur = []
        try:
            cur = list(bskel.get_editor_property("compatible_skeletons"))
        except Exception as e:
            p("[A] read fail: %s" % e)
        already = any(s.get_path_name() == sskel.get_path_name() for s in cur)
        if already:
            p("[A] already compatible, skip")
        else:
            try:
                bskel.set_editor_property("compatible_skeletons", cur + [sskel])
                saved = unreal.EditorAssetLibrary.save_asset(BLENDER_SKEL, only_if_is_dirty=True)
                p("[A] compatible_skeletons += MMD_Standard_Mesh_Skeleton (saved=%s)" % saved)
            except Exception as e:
                p("[A] set fail: %s" % e)
        # 验证
        try:
            now = [s.get_path_name() for s in bskel.get_editor_property("compatible_skeletons")]
            p("[A] verify: %s" % now)
        except Exception as e:
            p("[A] verify fail: %s" % e)
except Exception as e:
    p("[A] exception: %r" % e)
flush()

# ---- B. 脚趾链 ----
try:
    rig = unreal.load_asset(IKRIG)
    ctl = unreal.IKRigController.get_controller(rig)
    existing = [c.get_editor_property("chain_name") for c in ctl.get_retarget_chains()]
    p("[B] existing chains: %s" % existing)
    added = []
    for chain_name, start_bone in TOES_CHAINS:
        if chain_name in existing:
            continue
        try:
            ctl.get_ref_pose_transform_of_bone(start_bone)
            try:
                ctl.add_retarget_chain(chain_name, start_bone, start_bone, chain_name + "_goal")
            except Exception:
                ctl.add_retarget_chain(chain_name, start_bone, start_bone)
            added.append(chain_name)
            p("[B] added chain %s (%s)" % (chain_name, start_bone))
        except Exception:
            p("[B] bone %s MISSING on standard skeleton, skip" % start_bone)
    if added:
        unreal.EditorAssetLibrary.save_asset(IKRIG, only_if_is_dirty=True)
    # RTG 侧映射
    rtg = unreal.load_asset(RTG)
    rctl = unreal.IKRetargeterController.get_controller(rtg)
    for chain_name in added:
        try:
            rctl.set_source_chain(chain_name, chain_name)
            p("[B] rtg chain mapped: %s" % chain_name)
        except Exception as e:
            p("[B] rtg map fail %s: %s" % (chain_name, e))
    if added:
        unreal.EditorAssetLibrary.save_asset(RTG, only_if_is_dirty=True)
    p("[B] done, chains now: %s" % [c.get_editor_property("chain_name") for c in unreal.IKRigController.get_controller(rig).get_retarget_chains()])
except Exception as e:
    p("[B] exception: %r" % e)
flush()

# ---- C. Retarget Pose 校准 ----
# 实现细节见 _retarget_pose_calib.py (两参调用: create_retarget_pose(name, side))
try:
    rtg = unreal.load_asset(RTG)
    rctl = unreal.IKRetargeterController.get_controller(rtg)
    side = unreal.RetargetSourceOrTarget.SOURCE
    try:
        pose = rctl.create_retarget_pose("RetargetPose_AutoCalib", side)
        p("[C] retarget pose created: %s" % pose)
    except Exception as e:
        p("[C] create_retarget_pose fail (幂等: 同名已存在或参数不兼容): %s" % e)
    try:
        rctl.auto_align_all_bones(side)
        p("[C] auto_align_all_bones OK (SOURCE)")
        unreal.EditorAssetLibrary.save_asset(RTG, only_if_is_dirty=True)
        p("[C] RTG saved with aligned retarget pose")
    except Exception as e:
        p("[C] auto_align fail: %s" % e)
except Exception as e:
    p("[C] exception: %r" % e)

p("[optimize] DONE")
flush()

# -*- coding: utf-8 -*-
"""C 修正版: RTG Retarget Pose 校准 (两参调用, 幂等: 同名 Pose 已存在则跳过创建)。
结果追加写 _retarget_optimize_out.txt (前加空行分隔)"""
import io
import unreal

import sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.dirname(
    _os.path.dirname(_os.path.abspath(__file__))))))  # -> Scripts/MV
import mv_log
OUT = mv_log.report_path("_retarget_optimize_out.txt", stage="s04_anim")
RTG = "/Game/Characters/Rig/MMD/RTG_Manny_To_MMD_Standard"
POSE_NAME = "RetargetPose_AutoCalib"
L = []


def p(m):
    L.append(str(m))
    try:
        unreal.log(m)
    except Exception:
        pass


def flush():
    try:
        with io.open(OUT, "a", encoding="utf-8") as f:
            f.write("\n" + "\n".join(L))
    except Exception:
        pass


rtg = unreal.load_asset(RTG)
rctl = unreal.IKRetargeterController.get_controller(rtg)
side = unreal.RetargetSourceOrTarget.SOURCE  # 文档踩坑: 参数是 RetargetSourceOrTarget 枚举

# 1. 带名 Retarget Pose (两参均必填); 幂等: 已存在同名则跳过
try:
    existing = [p_.get_name() if hasattr(p_, "get_name") else str(p_)
                for p_ in rctl.get_retarget_poses()]
except Exception:
    existing = []
if POSE_NAME in existing:
    p("[C-fix] retarget pose '%s' already exists, skip create" % POSE_NAME)
else:
    try:
        r = rctl.create_retarget_pose(POSE_NAME, side)
        p("[C-fix] create_retarget_pose OK: %s" % r)
    except Exception as e:
        p("[C-fix] create_retarget_pose fail: %s" % e)

# 2. 全骨自动对齐 (硬编码 SOURCE, 不做枚举探测)
try:
    rctl.auto_align_all_bones(side)
    p("[C-fix] auto_align_all_bones OK (SOURCE)")
except Exception as e:
    p("[C-fix] auto_align_all_bones fail: %s" % e)

try:
    unreal.EditorAssetLibrary.save_asset(RTG, only_if_is_dirty=True)
    p("[C-fix] RTG saved")
except Exception as e:
    p("[C-fix] save fail: %s" % e)
p("[C-fix] DONE")
flush()

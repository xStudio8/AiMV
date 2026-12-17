# -*- coding: utf-8 -*-
"""探针 v4: 骨骼名匹配诊断 + 正确签名采样"""
import io
import os
import unreal

OUT = os.path.join(unreal.Paths.convert_relative_path_to_full(
    unreal.Paths.project_saved_dir()), "probe_dance4_result.txt")
lines = []


def p(s):
    lines.append(str(s))


def flush():
    with io.open(OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


ANIM = "/Game/MV/Motions/侠客行/侠客行-all"

anim = unreal.EditorAssetLibrary.load_asset(ANIM)
if not anim:
    p("NOT FOUND")
else:
    # 1. 尝试枚举骨架骨骼名
    skel = anim.get_editor_property("skeleton")
    names = None
    for attr in ("bone_names", "bone_tree", "raw_ref_bone_info"):
        try:
            v = skel.get_editor_property(attr)
            if v:
                if attr == "bone_tree":
                    try:
                        names = [b.get_editor_property("name") for b in v]
                    except Exception:
                        names = [str(b) for b in v]
                else:
                    names = [str(b) for b in v]
                p("skeleton %s -> %d 个, 前 80:" % (attr, len(names)))
                p("  %s" % names[:80])
                break
        except Exception:
            pass
    if names is None:
        p("无法枚举骨架骨骼名")

    # 2. 动画轨名匹配检查(各种命名变体)
    CANDIDATES = {
        "日文": ["センター", "グルーブ", "上半身", "左足", "右足", "左足首"],
        "英文": ["Center", "Groove", "UpperBody", "Upper Body", "LeftFoot", "Left Foot",
                "Hips", "Spine", "LeftLeg", "RightLeg"],
        "MMD4U_J_Bip": ["J_Bip_C_Hips", "J_Bip_C_Spine", "J_Bip_L_Foot", "J_Bip_R_Foot",
                        "J_Sec_L_Foot", "J_Bip_L_UpperLeg"],
        "全角IK": ["左足ＩＫ", "右足ＩＫ"],
    }
    for label, cands in CANDIDATES.items():
        hits = []
        for b in cands:
            try:
                if unreal.AnimationLibrary.does_bone_name_exist(anim, b):
                    hits.append(b)
            except Exception:
                pass
        p("  [%s] 命中: %s" % (label, hits or "无"))

    # 3. 正确签名采样(日文名, 带 extract_root_motion)
    FRAMES = [0, 1800, 3600, 7400]
    for b in ["センター", "左足", "右足", "上半身", "J_Bip_C_Hips", "LeftFoot"]:
        try:
            poses = unreal.AnimationLibrary.get_bone_poses_for_frame(
                anim, b, FRAMES, False)
        except Exception as e:
            p("  %s ERR: %s" % (b, e))
            continue
        if not poses:
            p("  %s: 无数据" % b)
            continue
        p("  %s:" % b)
        for fr, t in zip(FRAMES, poses):
            loc = t.translation
            p("    f%-5d pos=(%.2f,%.2f,%.2f)" % (fr, loc.x, loc.y, loc.z))
flush()
print("[ProbeDance4] done")

# -*- coding: utf-8 -*-
"""ACOM 换角管线共享常量与工具（compat / retarget / rebind 三脚本共用）。"""

import io
import os

import unreal

EPISODE_ROOT = "/Game/AnimationSample/Episodes/02_intro_beta"
CHARS_ROOT = "/Game/AnimationSample/Assets/characters"

MANNY_MESH = "/Game/Characters/Mannequins/Meshes/SKM_Manny"
QUINN_MESH = "/Game/Characters/Mannequins/Meshes/SKM_Quinn"
MANNY_IKRIG = "/Game/Characters/Mannequins/Rigs/IK_Mannequin"
SCHOOLGIRL_MESH = "/Game/SchoolGirl/Mesh/SK_SchoolGirl_CasualOutfit"
SCHOOLGIRL_IKRIG = "/Game/Characters/Rig/ACOM/IKR_SchoolGirl"

ACOM_RIG_ROOT = "/Game/Characters/Rig/ACOM"
TARGET_ANIM_ROOT = "/Game/Characters/Motions/Retargeted_AnimationSample"
TARGET_SEQ_ROOT = "/Game/MV/Sequences/AnimationSample_Remake"

# (角色, 资产目录, 骨架资产名, 网格资产名, 目标网格)
# Beta 走 SchoolGirl（男主换角）；其余保持 Manny。
CHARS = [
    ("Beta", "ch_beta_ue", "Beta_Skel", "Beta_SK", SCHOOLGIRL_MESH),
    ("Gamma", "ch_gamma_ue", "Gamma_Skel", "Gamma_SK", MANNY_MESH),
    ("Alpha", "ch_alpha_ue", "Alpha_Skel", "Alpha_SK", MANNY_MESH),
    ("Delta", "ch_delta_ue", "Delta_Skel", "Delta_SK", MANNY_MESH),
    ("Omega", "ch_omega_ue", "Omega_Skel", "Omega_SK", MANNY_MESH),
    ("Robot", "ch_robot_ue", "Robot_Skel", "Robot_SK", MANNY_MESH),
]


def char_paths(entry):
    name, folder, skel_name, mesh_name, target_mesh = entry
    base = "%s/%s/Rigs" % (CHARS_ROOT, folder)
    is_sg = target_mesh == SCHOOLGIRL_MESH
    return {
        "name": name,
        "skel": "%s/%s" % (base, skel_name),
        "mesh": "%s/%s" % (base, mesh_name),
        "target_mesh": target_mesh,
        "target_ikrig": SCHOOLGIRL_IKRIG if is_sg else MANNY_IKRIG,
        "target_anim_dir": "%s/%s%s" % (TARGET_ANIM_ROOT, name, "_SG" if is_sg else ""),
        "ikrig": "%s/IKR_%s" % (ACOM_RIG_ROOT, name),
        "rtg": "%s/RTG_%s_To_%s" % (ACOM_RIG_ROOT, name,
                                    "SchoolGirl" if is_sg else "Mannequin"),
    }


# 源骨架 -> 目标骨架的重定向链：链名与 IK_Mannequin 的同名链对齐。
# start/end 按候选顺序取第一个存在的骨名；单骨链 start == end。
CHAIN_DEFS = [
    ("Root", ["root"], ["root"]),
    ("Spine", ["spinepelvis_env", "spine_first_env"],
     ["spinechest_env", "spine4_env", "spine3_env"]),
    ("Neck", ["headneck_0_env"], ["headneck_2_env", "headneck_1_env"]),
    ("Head", ["head_env"], ["headend_jnt", "head_2_env", "head_1_env"]),
    ("LeftClavicle", ["l_arm_clavicle_env", "l_shoulder_env"],
     ["l_arm_clavicle_env", "l_shoulder_env"]),
    ("LeftArm", ["l_arm_shouldertwist0_env"],
     ["l_arm_hand_env", "l_arm_wrist_env", "l_arm_fingers_env"]),
    ("RightClavicle", ["r_arm_clavicle_env", "r_shoulder_env"],
     ["r_arm_clavicle_env", "r_shoulder_env"]),
    ("RightArm", ["r_arm_shouldertwist0_env"],
     ["r_arm_hand_env", "r_arm_wrist_env", "r_arm_fingers_env"]),
    ("LeftLeg", ["l_leg_hip_env", "l_hip_env"], ["l_leg_ankle_env"]),
    ("RightLeg", ["r_leg_hip_env", "r_hip_env"], ["r_leg_ankle_env"]),
]


def load(path):
    return unreal.load_asset(path)


def create_asset(path, cls):
    """UE5.8: EditorAssetLibrary.create_asset 已移除, 用 AssetTools + 同名 Factory。"""
    name = path.rsplit("/", 1)[-1]
    pkg = path.rsplit("/", 1)[0]
    tools = unreal.AssetToolsHelpers.get_asset_tools()
    cls_name = cls.static_class().get_name().lower()
    factories = [None]
    for attr in dir(unreal):
        if "Factory" in attr and cls_name.replace("definition", "") in attr.lower():
            factories.append(getattr(unreal, attr))
    for f in factories:
        try:
            inst = f() if isinstance(f, type) else None
            a = tools.create_asset(name, pkg, cls, inst)
            if a:
                return a
        except Exception:
            continue
    return None


def resolve_chains(bone_names):
    """返回 (chains, missing)；chains=[(链名, start, end)]"""
    bones = set(bone_names)
    chains, missing = [], []
    for chain, starts, ends in CHAIN_DEFS:
        s = next((b for b in starts if b in bones), None)
        e = next((b for b in ends if b in bones), None)
        if s and e:
            chains.append((chain, s, e))
        else:
            missing.append("%s(start=%s,end=%s)" % (chain, s, e))
    return chains, missing


def collect_anims(ar, skel_path):
    """扫描整个 episode 的 AnimWorkspace，返回绑在该骨架上的 AnimSequence AssetData。"""
    from collections import OrderedDict
    out = OrderedDict()
    for ad in ar.get_assets_by_path(EPISODE_ROOT, recursive=True):
        if "AnimSequence" not in str(ad.asset_class_path.asset_name):
            continue
        obj = unreal.load_asset(str(ad.package_name))
        if obj is None:
            continue
        try:
            skel = obj.get_editor_property("skeleton")
        except Exception:
            continue
        if skel and skel.get_path_name().split(".")[0] == skel_path:
            out[str(ad.package_name)] = ad
    return list(out.values())


def bone_names_from_anim(anim):
    try:
        return [str(n) for n in unreal.AnimationLibrary.get_animation_track_names(anim)]
    except Exception:
        return []


def anim_length(anim):
    try:
        v = anim.get_play_length()
        if v and float(v) > 0:
            return float(v)
    except Exception:
        pass
    return 5.0


def motion_stats(anim, samples=None):
    """返回 (轨道数, 有变化的轨道数)。0 变化 = 静止(重定向失败)。"""
    al = unreal.AnimationLibrary
    names = bone_names_from_anim(anim)
    if samples is None:
        L = anim_length(anim)
        samples = [0.0, L * 0.25, L * 0.5, L * 0.75, L * 0.999]
    moving = 0
    for n in names:
        vals = []
        for t in samples:
            try:
                tr = al.get_bone_pose_for_time(anim, n, t, False)
                r = tr.get_editor_property("rotation")
                v = tr.get_editor_property("translation")
                vals.append((r.x, r.y, r.z, r.w, v.x, v.y, v.z))
            except Exception:
                break
        if len(vals) == len(samples) and max(
                max(abs(x[k] - vals[0][k]) for k in range(7)) for x in vals[1:]) > 0.001:
            moving += 1
    return len(names), moving


def bone_motion(anim, names, samples=(0.0, 0.8, 1.6)):
    """返回 {骨名: 跨采样帧的最大四元数差}，用于确认肢体真的动了。"""
    al = unreal.AnimationLibrary
    avail = set(bone_names_from_anim(anim))
    out = {}
    for n in names:
        if n not in avail:
            continue
        vals = []
        for t in samples:
            try:
                q = al.get_bone_pose_for_time(anim, n, t, False).get_editor_property("rotation")
                vals.append((q.x, q.y, q.z, q.w))
            except Exception:
                vals = []
                break
        if len(vals) == len(samples):
            out[n] = round(max(sum(abs(v[k] - vals[0][k]) for k in range(4))
                               for v in vals[1:]), 4)
    return out


def write_report(script_file, name, lines):
    try:
        import sys as _sys
        _mv = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        if _mv not in _sys.path:
            _sys.path.insert(0, _mv)
        import mv_log
        return mv_log.write_text(name, lines)
    except Exception:
        out = os.path.join(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__))), "Saved", "MV", "Log", name)
        try:
            with io.open(out, "w", encoding="utf-8") as f:
                f.write("\n".join(lines))
        except Exception:
            pass
        return out

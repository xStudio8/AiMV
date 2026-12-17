# -*- coding: utf-8 -*-
"""
全面修复: 全 FK 数据下关闭腿部/全部 MMD IK
A. 两个 ABP_Post: 所有 MMDPmxConstraintAnimGraphNode(含 AnimGraph 与事件图 Ubergraph 副本)的 ik_alpha 全部置 0
   先编译 -> 修改 -> 直接保存(不再编译), 再重新加载验证落盘结果
B. /Game/MV/Motions/侠客行/侠客行-all: 删除全静止的 MMD IK 骨骼轨(足IK/つま先IK/ik親/操作中心)
C. 两个主序列: 检查舞蹈绑定是否有效, 输出报告
"""
# 目录重组: 自动上溯定位 MV 根(含 mv_log.py), 与脚本所在层级无关
import os as _os, sys as _sys
_p = _os.path.dirname(_os.path.abspath(__file__))
while _p and not _os.path.isfile(_os.path.join(_p, 'mv_log.py')):
    _q = _os.path.dirname(_p)
    if _q == _p:
        break
    _p = _q
if _p and _p not in _sys.path:
    _sys.path.insert(0, _p)

import io
import os
import unreal

from mv_log import report_path
OUT = report_path("fix_full_ik_result.txt")
lines = []


def p(s):
    lines.append(str(s))


def flush():
    with io.open(OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


ABPS = [
    "/Game/Character/LanYing/Rig/ABP_Post_LanYing",
    "/Game/Character/LanRuo/Rig/ABP_Post_lanruo_Apose",
]
DANCE = "/Game/MV/Motions/侠客行/侠客行-all"
SEQS = [
    "/Game/MV/彩虹节拍/Sequences/MV_LanRuo",
    "/Game/MV/彩虹节拍/Sequences/MV_LanYing",
]
IK_BONES = [
    "操作中心", "左足ＩＫ", "右足ＩＫ", "左足ik親", "右足ik親",
    "左つま先ＩＫ", "右つま先ＩＫ", "左足ＩＫＬ", "右足ＩＫＲ",
]

# ---------------- A. ABP: 全部 IK 节点 ik_alpha -> 0 ----------------
for ABP_PATH in ABPS:
    p("=" * 60)
    p("ABP: %s" % ABP_PATH)
    abp = unreal.EditorAssetLibrary.load_asset(ABP_PATH)
    if not abp:
        p("  NOT FOUND")
        continue

    def ik_nodes():
        out = []
        for obj in unreal.ObjectIterator():
            try:
                if obj.get_class().get_name() != "MMDPmxConstraintAnimGraphNode":
                    continue
                if ABP_PATH not in obj.get_path_name():
                    continue
                if len(obj.get_editor_property("node").get_editor_property("ik_chains")) == 0:
                    continue
                out.append(obj)
            except Exception:
                pass
        return out

    # 1. 编译一次, 让事件图/图内副本刷新
    try:
        unreal.AnimBlueprintLibrary.reinstance_blueprint(abp) if hasattr(
            unreal, "AnimBlueprintLibrary") else None
        unreal.BlueprintEditorLibrary.compile_blueprint(abp)
        p("  compile OK")
    except Exception as e:
        p("  compile err: %s" % e)

    # 2. 修改所有含 IK 链的节点副本(AnimGraph + Ubergraph + CDO)
    targets = ik_nodes()
    p("  IK 节点副本数: %d" % len(targets))
    for obj in targets:
        node = obj.get_editor_property("node")
        n = len(node.get_editor_property("ik_chains"))
        old = list(node.get_editor_property("ik_alpha"))
        node.set_editor_property("ik_alpha", [0.0] * n)
        obj.set_editor_property("node", node)
        try:
            obj.modify()
        except Exception:
            pass
        p("    %s | %s -> %s" % (
            obj.get_path_name().split(ABP_PATH)[-1], old,
            list(obj.get_editor_property("node").get_editor_property("ik_alpha"))))

    # 3. 直接保存, 不再编译
    ok = unreal.EditorAssetLibrary.save_asset(ABP_PATH, only_if_is_dirty=False)
    p("  saved: %s" % ok)
    flush()

# 重新加载, 验证落盘
p("=" * 60)
p("重新加载验证:")
for ABP_PATH in ABPS:
    abp = unreal.EditorAssetLibrary.load_asset(ABP_PATH)
    if not abp:
        p("  %s NOT FOUND" % ABP_PATH)
        continue
    vals = []
    for obj in unreal.ObjectIterator():
        try:
            if obj.get_class().get_name() != "MMDPmxConstraintAnimGraphNode":
                continue
            if ABP_PATH not in obj.get_path_name():
                continue
            node = obj.get_editor_property("node")
            if len(node.get_editor_property("ik_chains")) == 0:
                continue
            vals.append((obj.get_path_name().split(ABP_PATH)[-1],
                         list(node.get_editor_property("ik_alpha"))))
        except Exception:
            pass
    p("  %s" % ABP_PATH)
    for name, al in vals:
        p("    %s -> %s" % (name, al))
flush()

# ---------------- B. 侠客行-all: 删除全静止 IK 骨轨 ----------------
p("=" * 60)
p("DANCE: %s" % DANCE)
try:
    anim = unreal.EditorAssetLibrary.load_asset(DANCE)
    if not anim:
        p("  NOT FOUND")
    else:
        skeleton_name = anim.get_editor_property("skeleton").get_name()
        raw = unreal.AnimationLibrary.find_bone_animation_tracks_for_skeleton if False else None
        # 用控制器接口: 遍历骨骼轨
        ctr = anim.get_editor_property("skeleton")
        all_bones = unreal.AnimationLibrary.get_bone_tracks_for_animation(anim) \
            if hasattr(unreal.AnimationLibrary, "get_bone_tracks_for_animation") else []
        removed = []
        for bone in all_bones:
            if bone not in IK_BONES:
                continue
            keys = unreal.AnimationLibrary.get_position_keys(anim, bone)
            if len(keys) <= 1:
                try:
                    unreal.AnimationLibrary.remove_bone_track(anim, bone)
                    removed.append("%s(静止,%d帧)" % (bone, len(keys)))
                except Exception as e:
                    p("  remove %s err: %s" % (bone, e))
        p("  骨轨总数: %d, 删除: %s" % (len(all_bones), removed or "无"))
        ok = unreal.EditorAssetLibrary.save_asset(DANCE, only_if_is_dirty=True)
        p("  saved: %s" % ok)
except Exception as e:
    p("  err: %s")
flush()

# ---------------- C. 序列绑定检查 ----------------
for SEQ in SEQS:
    p("=" * 60)
    p("SEQ: %s" % SEQ)
    try:
        seq = unreal.EditorAssetLibrary.load_asset(SEQ)
        if not seq:
            p("  NOT FOUND")
            continue
        ms = seq.get_editor_property("movie_scene")
        for track in ms.get_master_tracks():
            p("  master track: %s" % track.get_class().get_name())
        for binding in ms.get_bindings():
            gt = binding.get_tracks()
            kinds = [t.get_class().get_name() for t in gt]
            for t in gt:
                if t.get_class().get_name() in ("MovieSceneSkeletalAnimationTrack",):
                    seg = t.get_sections()
                    anims = []
                    for s in seg:
                        try:
                            a = s.get_editor_property("params").get_editor_property("animation")
                            anims.append(a.get_name() if a else "None")
                        except Exception:
                            anims.append("?")
                    p("  binding '%s' SkeletalTrack sections=%s" % (
                        binding.get_name(), anims))
    except Exception as e:
        p("  err: %s" % e)
flush()

print("[FixFullIK] done")

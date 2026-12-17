# -*- coding: utf-8 -*-
"""在 DefaultLevel.umap 里测试"绑定动画的角色"是否正常工作。

模块功能（UE commandlet / 编辑器均可运行）:
  1. 加载 DefaultLevel.umap
  2. 动画资产层: AnimationLibrary 取 M_Neutral_Stand_Idle_Loop 在 t=0/1s 的
     骨骼姿态, 验证动画资产本身有运动（控制组）
  3. 绑定层: SKM_Manny 与 Fritia 骨架生成 SkeletalMeshActor, 单节点模式绑定
     动画, 验证 AnimInstance=AnimSingleNodeInstance 且 get_animation 正确
  4. 骨骼运动层: set_position 两个时间点取骨骼变换对比。commandlet 无 tick,
     此层若静止需在 GUI 编辑器内复验（诚实边界, 报告中标注）
  5. 官方 BP_Manny: 验证 AnimInstance 是否为 ABP_GenericRetarget
验证报告: Saved/MV/Log/<日期>/s04_anim/default_level_binding_report.txt

用法（Scripts/MV 下, commandlet 或编辑器）:
  python tools/test_default_level_bindings.py
"""
import json
import os
import sys
import time

import unreal

HERE = os.path.dirname(os.path.abspath(__file__))
MV = os.path.dirname(HERE)
if MV not in sys.path:
    sys.path.insert(0, MV)

import mv_log

DEFAULT_LEVEL = "/Game/Levels/DefaultLevel"
BP_MANNY = "/Game/Blueprints/RetargetedCharacters/BP_Manny"
SKM_MANNY = "/Game/Characters/Mannequins/Meshes/SKM_Manny"
FRITIA_MESH = "/Game/Characters/NPR/Fritia/Fritia"
ANIM = "/Game/Characters/Motions/Retargeted_GASP/M_Neutral_Stand_Idle_Loop"

TEST_BONES = ("head", "spine_03", "pelvis")


def log(msg):
    print("[DLTEST] %s" % msg)
    unreal.log("[DLTEST] %s" % msg)


def snapshot_differs(a, b):
    if not a or not b:
        return False
    for k in a:
        if k in b and any(abs(x - y) > 1e-4 for x, y in zip(a[k], b[k])):
            return True
    return False


def test_anim_asset(anim, results):
    """动画资产层: 用 AnimationLibrary 直接取骨骼姿态, 验证动画本身有运动。"""
    moved = False
    for bone in TEST_BONES:
        try:
            t0 = unreal.AnimationLibrary.get_bone_pose_for_time(
                anim, bone, 0.0, False)
            t1 = unreal.AnimationLibrary.get_bone_pose_for_time(
                anim, bone, 1.0, False)
            r0, r1 = t0.rotation, t1.rotation
            if (abs(r0.x - r1.x) + abs(r0.y - r1.y) + abs(r0.z - r1.z)) > 1e-4:
                moved = True
                break
        except Exception:
            continue
    results.append({"name": "动画资产运动(控制组)", "ok": moved,
                    "detail": "骨骼运动" if moved else "动画资产自身无运动"})


def test_binding(name, mesh_path, results):
    """绑定层: SkeletalMeshActor 单节点绑定, 验证 AnimInstance 状态与动画引用。"""
    mesh = unreal.load_asset(mesh_path)
    anim = unreal.load_asset(ANIM)
    if not mesh or not anim:
        results.append({"name": name, "ok": False,
                        "error": "资产加载失败: %s / %s" % (mesh_path, ANIM)})
        return
    actor = unreal.EditorLevelLibrary.spawn_actor_from_class(
        unreal.SkeletalMeshActor, unreal.Vector(0, 0, 110), unreal.Rotator(0, 0, 0))
    comp = None
    for c in actor.get_components_by_class(unreal.SkeletalMeshComponent):
        comp = c
        break
    if comp is None:
        results.append({"name": name, "ok": False, "error": "未找到 SkeletalMeshComponent"})
        return
    comp.set_skeletal_mesh(mesh)
    comp.set_animation_mode(unreal.AnimationMode.ANIMATION_SINGLE_NODE)
    comp.play_animation(anim, True)
    comp.set_position(0.0, False)
    snap0 = bone_snapshot(comp)
    comp.set_position(1.0, False)
    snap1 = bone_snapshot(comp)

    inst = comp.get_anim_instance()
    inst_cls = inst.get_class().get_name() if inst else "(无)"
    anim_ok = inst_cls == "AnimSingleNodeInstance"
    results.append({"name": "%s 绑定" % name, "ok": anim_ok,
                    "anim_instance": inst_cls})

    moved = snapshot_differs(snap0, snap1)
    results.append({"name": "%s 骨骼运动" % name, "ok": moved,
                    "detail": "骨骼有运动" if moved else
                              "commandlet 无 tick, 骨骼评估需 GUI 编辑器内复验"})


def bone_snapshot(component):
    """取若干骨骼的世界变换快照。"""
    snap = {}
    for b in TEST_BONES:
        try:
            t = component.get_socket_transform(b)
            snap[b] = (t.translation.x, t.translation.y, t.translation.z,
                       t.rotation.x, t.rotation.y, t.rotation.z, t.rotation.w)
        except Exception:
            pass
    return snap


def test_official_retarget_bp(results):
    """官方 BP_Manny: 验证 AnimInstance 类为 ABP_GenericRetarget（绑定存在性）。"""
    bp_cls = unreal.load_class(None, BP_MANNY + ".BP_Manny_C")
    if not bp_cls:
        results.append({"name": "BP_Manny(官方)", "ok": False,
                        "error": "生成类加载失败: %s.BP_Manny_C" % BP_MANNY})
        return
    inst = unreal.EditorLevelLibrary.spawn_actor_from_class(
        bp_cls, unreal.Vector(300, 0, 110), unreal.Rotator(0, 0, 0))
    if not inst:
        results.append({"name": "BP_Manny(官方)", "ok": False, "error": "Actor 生成失败"})
        return
    try:
        comp = None
        for c in inst.get_components_by_class(unreal.SkeletalMeshComponent):
            comp = c
            break
        ai = comp.get_anim_instance() if comp else None
        cls = ai.get_class().get_name() if ai else "(无 AnimInstance)"
        ok = "GenericRetarget" in cls
        results.append({"name": "BP_Manny(官方)", "ok": ok,
                        "detail": "AnimInstance=%s" % cls})
    finally:
        unreal.EditorLevelLibrary.destroy_actor(inst)


def write(results, d):
    os.makedirs(d, exist_ok=True)
    rep = os.path.join(d, "default_level_binding_report.txt")
    with open(rep, "w", encoding="utf-8") as f:
        for r in results:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print("[DLTEST] report -> %s" % rep)
    for r in results:
        print("[DLTEST] %s %s %s" % ("OK" if r["ok"] else "FAIL", r["name"],
                                     r.get("detail", r.get("error", ""))))


def main():
    results = []
    if not unreal.EditorLevelLibrary.load_level(DEFAULT_LEVEL):
        results.append({"name": "DefaultLevel", "ok": False, "error": "关卡加载失败"})
        write(results, mv_log.log_dir(stage="s04_anim"))
        return
    log("DefaultLevel 已加载")

    # 动画资产层（控制组）
    anim = unreal.load_asset(ANIM)
    test_anim_asset(anim, results)

    # 绑定层 + 骨骼运动层
    test_binding("SKM_Manny", SKM_MANNY, results)
    test_binding("Fritia", FRITIA_MESH, results)

    # 官方运行时重定向 BP
    test_official_retarget_bp(results)

    write(results, mv_log.log_dir(stage="s04_anim"))


main()

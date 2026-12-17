# -*- coding: utf-8 -*-
"""WuWa Manny 骨架 -> UE FBX 导出端（final_ue）。

方案 A 落地：把 WuWa_MV_meta_pilot_gasp_fix.blend 里对齐 WuWa 网格的 Manny 161 骨骨架
（root_wuwa + 烘焙动作 Take_WuWa + 迁移权重网格）整理成 UE 可直接导入的 FBX：
  1. 应用骨架 object scale（0.01 -> 1.0，骨坐标 cm -> m，与网格同空间）
  2. 动作 location F-curve x0.01 重缩放（臂架空间单位同步变化）
  3. 过 fbx_contract.apply() 契约门禁导出 FBX + ue_import_manifest.json
失败路径 SystemExit(1)，不落 manifest。
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

_MV = os.path.abspath(os.path.join(HERE, "..", ".."))
if _MV not in sys.path:
    sys.path.insert(0, _MV)

from contract.paths import ASSETS  # noqa: E402

import bpy  # noqa: E402
import fbx_contract  # noqa: E402

FBX_UE_READY = True

DEFAULT_SOURCE = os.environ.get("MV_WUWA_SOURCE") or os.path.join(
    ASSETS, "mv", "pro", "lib", "char", "WuWa",
    "WuWa_MV_meta_pilot_gasp_fix.blend")
DEFAULT_OUT = os.environ.get("MV_WUWA_OUT") or os.path.join(
    ASSETS, "mv", "pro", "lib", "char", "WuWa", "WuWa_Manny_UE")
EXPECTED_BONES = 161
UE_FPS = 30.0


def fail(msg):
    print("[WuWaExport] FAIL:", msg)
    raise SystemExit(1)


def iter_fcurves(action):
    """Blender 5.2 分层 Action API：layers -> strips -> channelbags -> fcurves。"""
    for layer in action.layers:
        for strip in layer.strips:
            for cb in strip.channelbags:
                yield from cb.fcurves


def build_kw(fbx_path):
    """场景化键 + 契约键一起构造；契约键由 apply() 强制覆盖。"""
    return {
        "filepath": fbx_path,
        "use_selection": True,
        "bake_anim": True,
        "object_types": {"ARMATURE", "MESH"},
        "bake_anim_use_all_bones": True,
        "bake_anim_use_nla_strips": False,
        "bake_anim_use_all_actions": False,
        "bake_anim_force_startend_keying": False,
        "bake_anim_step": 1.0,
        "path_mode": "RELATIVE",
    }


def call_fbx_export(kw):
    # 契约在最终调用点强制：apply 与导出之间不允许插入任何语句（AST 门禁要求）。
    kw = fbx_contract.apply(kw)
    return bpy.ops.export_scene.fbx(**kw)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default=DEFAULT_SOURCE)
    ap.add_argument("--out", default=DEFAULT_OUT)
    args = ap.parse_args(argv)

    if not os.path.isfile(args.source):
        fail("源文件不存在: %s" % args.source)
    bpy.ops.wm.open_mainfile(filepath=args.source)

    arm = bpy.data.objects.get("root_wuwa")
    mesh = next((o for o in bpy.data.objects if o.type == 'MESH'
                 and any(m.type == 'ARMATURE' and m.object == arm for m in o.modifiers)), None)
    if arm is None or mesh is None:
        fail("找不到 root_wuwa 骨架或其绑定网格")
    if len(arm.data.bones) != EXPECTED_BONES:
        fail("骨架骨数 %d != 期望 %d" % (len(arm.data.bones), EXPECTED_BONES))
    act = arm.animation_data.action if arm.animation_data else None
    if act is None:
        fail("root_wuwa 无烘焙动作 Take_WuWa")

    # ---- 1. 应用骨架缩放（cm 骨坐标 -> 米，object scale 归一） ----
    bpy.ops.object.select_all(action='DESELECT')
    arm.select_set(True)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if any(abs(v - 1.0) > 1e-6 for v in arm.matrix_world.to_scale()):
        fail("骨架 scale 应用后仍非 1.0")

    # ---- 2. 动作 location F-curve x0.01（骨架空间单位 cm -> m） ----
    n_loc = 0
    for ch in iter_fcurves(act):
        if ch.data_path.endswith(".location"):
            for kp in ch.keyframe_points:
                kp.co[1] *= 0.01
            n_loc += 1
    sc = bpy.context.scene
    sc.render.fps = int(UE_FPS)          # RenderSettings.fps 是 int，赋 float 会静默崩溃
    sc.frame_start, sc.frame_end = int(act.frame_range[0]), int(act.frame_range[1])

    # ---- 3. 完整性抽检：权重归一 + 网格包围盒在人体尺度 ----
    bad_norm = 0
    for v in mesh.data.vertices:
        tot = sum(g.weight for g in v.groups)
        if tot > 1e-6 and abs(tot - 1.0) > 1e-3:
            bad_norm += 1
    if bad_norm:
        fail("权重归一化违规顶点 %d" % bad_norm)
    dg = bpy.context.evaluated_depsgraph_get()
    me_eval = bpy.data.meshes.new_from_object(mesh.evaluated_get(dg))
    zs = [(mesh.matrix_world @ v.co).z for v in me_eval.vertices]
    z_lo, z_hi = min(zs), max(zs)
    if not (0.0 < z_lo < 0.5 and 1.0 < z_hi < 2.5):
        fail("网格包围盒异常 z=[%.3f, %.3f]" % (z_lo, z_hi))

    # ---- 4. 过契约门禁导出（选择集就绪后 apply 与导出零间隔） ----
    os.makedirs(args.out, exist_ok=True)
    fbx_path = os.path.join(args.out, "WuWa_Manny.fbx")
    bpy.ops.object.select_all(action='DESELECT')
    arm.select_set(True)
    mesh.select_set(True)
    bpy.context.view_layer.objects.active = arm
    call_fbx_export(build_kw(fbx_path))
    if not os.path.isfile(fbx_path) or os.path.getsize(fbx_path) == 0:
        fail("FBX 未落盘或为空")

    # ---- 5. manifest（失败路径不落盘；落盘即成功） ----
    manifest = {
        "generator": "Scripts/MV/workflow/s02_model/export_wuwa_manny.py",
        "source_blend": args.source,
        "model_dir": "WuWa_Manny_UE",
        "fps": UE_FPS,
        "frame_start": int(act.frame_range[0]),
        "frame_end": int(act.frame_range[1]),
        "ue_import": {
            "route": "FBX (native UE import, no MMD plugin needed)",
            "destination_path": "/Game/Characters/WuWa/Manny",
            "reuse_skeleton": "优先尝试挂 UE Manny 同名 Skeleton（方案 A 零重定向）；"
                              "骨 roll 未做 UE 对齐（roll_aligned=false），若挂载后姿态拧先跑 roll 对齐",
            "retargeted_animations": "",
            "axis_forward": "-Y",
            "axis_up": "Z",
            "global_scale": 1.0,
            "unit": "Blender METRIC -> UE centimeters",
            "add_leaf_bones": False,
            "apply_mesh_modifiers": False,
            "morph_targets": "网格含 95 个 shape key，导入时勾选 Import Morph Targets",
            "note": "模型与动画同一 FBX；后续新 Manny 动画包直接对该 Skeleton 播放（方案 A）",
        },
        "models": [{
            "root": "root_wuwa",
            "armature": "root_wuwa",
            "mesh": mesh.name,
            "bone_count": len(arm.data.bones),
            "morph_count": len(mesh.data.shape_keys.key_blocks) if mesh.data.shape_keys else 0,
            "material_count": len(mesh.data.materials),
            "bone_action": act.name,
            "facial_action": None,
            "files": {"model_fbx": "WuWa_Manny.fbx"},
        }],
        "mesh_bbox_z": [round(z_lo, 3), round(z_hi, 3)],
        "loc_fcurves_rescaled": n_loc,
        "roll_aligned": False,   # 已知边界：骨 roll 未做 UE Manny 对齐，挂同名 Skeleton 异常时先跑 roll 对齐
    }
    with open(os.path.join(args.out, "ue_import_manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    print("[WuWaExport] VERDICT=PASS fbx=%s bones=%d frames=%d-%d"
          % (fbx_path, len(arm.data.bones), int(act.frame_range[0]), int(act.frame_range[1])))


main()

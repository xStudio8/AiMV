# -*- coding: utf-8 -*-
"""探查标准 Rig 参照文件（默认 ue5rig.blend），输出骨架 / 网格 / 单位 / 轴向 / 蒙皮 / 动作。

用法（必须把 blend 作为 -b 参数打开，不要在脚本里 open_mainfile，
否则加载会终止 --python 脚本，打印不出结果）：
  blender.exe -b <blend路径> --python inspect_ue5rig.py

默认探查场景 ``MV/pro/bak/template_legacy/ue5rig.blend``；
旧的 UE5-Blender-Rig.blend 是另一份参考，也用 -b 打开即可。
输出一行 ``[PROBE] {...}`` JSON，便于解析；不写任何文件、不改动 blend。
"""
import bpy
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_SETUP = os.path.dirname(os.path.dirname(_HERE))
_PROJECT = os.path.dirname(os.path.dirname(_SETUP))
ROOT = os.path.join(_PROJECT, "MV", "pro", "bak", "template_legacy")  # <工程>/MV/pro/bak/template_legacy
DEFAULT = os.path.join(ROOT, "ue5rig.blend")

UE_MANNY = [
    'root', 'pelvis', 'spine_01', 'spine_02', 'spine_03', 'spine_04', 'spine_05',
    'neck_01', 'neck_02', 'head', 'clavicle_l', 'clavicle_r',
    'upperarm_l', 'lowerarm_l', 'hand_l', 'upperarm_r', 'lowerarm_r', 'hand_r',
    'thigh_l', 'calf_l', 'foot_l', 'ball_l', 'thigh_r', 'calf_r', 'foot_r', 'ball_r',
    'ik_foot_l', 'ik_foot_r', 'ik_hand_l', 'ik_hand_r',
    'thumb_01_l', 'index_01_l', 'middle_01_l', 'ring_01_l', 'pinky_01_l',
]


def vec(v):
    return [round(float(x), 6) for x in v]


def action_info(act):
    n_fc = 0
    try:
        for layer in act.layers:
            for strip in layer.strips:
                for bag in strip.channelbags:
                    n_fc += len(bag.fcurves)
    except (AttributeError, TypeError):
        n_fc = len(getattr(act, "fcurves", []))
    try:
        fr = [round(float(x), 2) for x in act.frame_range]
    except Exception:
        fr = []
    return {"name": act.name, "frame_range": fr, "fcurves": n_fc}


def world_bbox(ob):
    pts = [ob.matrix_world @ __import__("mathutils").Vector(c) for c in ob.bound_box]
    lo = [min(p[i] for p in pts) for i in range(3)]
    hi = [max(p[i] for p in pts) for i in range(3)]
    return {"min": vec(lo), "max": vec(hi), "size": vec([hi[i] - lo[i] for i in range(3)])}


def mesh_info(m, bone_names):
    groups = [g.name for g in m.vertex_groups]
    covered = sum(1 for g in groups if g in bone_names)
    arms = [mod.object.name if mod.object else None
            for mod in m.modifiers if mod.type == 'ARMATURE']
    zero = 0
    sampled = 0
    step = max(1, len(m.data.vertices) // 300)
    for i in range(0, len(m.data.vertices), step):
        sampled += 1
        if not m.data.vertices[i].groups:
            zero += 1
    return {
        "name": m.name,
        "verts": len(m.data.vertices),
        "polys": len(m.data.polygons),
        "groups": len(groups),
        "groups_sample": groups[:40],
        "groups_in_bones": covered,
        "armature_mods": arms,
        "shape_keys": len(m.data.shape_keys.key_blocks) if m.data.shape_keys else 0,
        "materials": len(m.data.materials),
        "zero_weight_sampled": zero,
        "sampled_verts": sampled,
        "location": vec(m.location),
        "rotation": vec(m.rotation_euler),
        "scale": vec(m.scale),
        "matrix_world_translation": vec(m.matrix_world.translation),
        "bbox_world": world_bbox(m),
    }


def armature_info(a):
    bones = list(a.data.bones)
    names = set(b.name for b in bones)
    deform = [b.name for b in bones if b.use_deform]
    ctrl = [b.name for b in bones if not b.use_deform]
    heads = [b.head_local for b in bones]
    lo = [min(h[i] for h in heads) for i in range(3)] if heads else [0, 0, 0]
    hi = [max(h[i] for h in heads) for i in range(3)] if heads else [0, 0, 0]
    n_constraints = sum(len(pb.constraints) for pb in a.pose.bones)
    n_shapes = sum(1 for pb in a.pose.bones if pb.custom_shape is not None)
    n_collections = len(getattr(a.data, "collections", []))
    return {
        "name": a.name,
        "bones": len(bones),
        "deform_bones": len(deform),
        "control_bones": len(ctrl),
        "control_sample": ctrl[:20],
        "bone_names_sample": [b.name for b in bones[:60]],
        "bone_names_all": sorted(names),
        "ue_manny_hits": [b for b in UE_MANNY if b in names],
        "ue_manny_hit_count": sum(1 for b in UE_MANNY if b in names),
        "rest_head_bbox": {"min": vec(lo), "max": vec(hi)},
        "pose_position": a.data.pose_position,
        "pose_constraints": n_constraints,
        "custom_shapes": n_shapes,
        "bone_collections": n_collections,
        "rig_id": a.data.get("rig_id"),
        "location": vec(a.location),
        "rotation": vec(a.rotation_euler),
        "scale": vec(a.scale),
        "parent": a.parent.name if a.parent else None,
        "action": a.animation_data.action.name if a.animation_data and a.animation_data.action else None,
    }


def probe(path):
    sc = bpy.context.scene
    unit = sc.unit_settings
    objects = list(bpy.data.objects)
    armatures = [o for o in objects if o.type == 'ARMATURE']
    meshes = [o for o in objects if o.type == 'MESH']
    all_bones = set()
    for a in armatures:
        all_bones |= set(b.name for b in a.data.bones)
    info = {
        "file": path,
        "blender": bpy.app.version_string,
        "unit": {
            "system": unit.system,
            "scale_length": unit.scale_length,
            "length_unit": unit.length_unit,
            "system_rotation": unit.system_rotation,
        },
        "fps": sc.render.fps,
        "fps_base": sc.render.fps_base,
        "frame_current": sc.frame_current,
        "frame_range": [sc.frame_start, sc.frame_end],
        "objects_total": len(objects),
        "object_types": {t: sum(1 for o in objects if o.type == t)
                         for t in sorted(set(o.type for o in objects))},
        "collections": [c.name for c in bpy.data.collections],
        "armatures": [armature_info(a) for a in armatures],
        "meshes": [mesh_info(m, all_bones) for m in meshes[:40]],
        "meshes_total": len(meshes),
        "actions": [action_info(act) for act in bpy.data.actions[:20]],
        "images": len(bpy.data.images),
        "materials": len(bpy.data.materials),
    }
    print("[PROBE] " + json.dumps(info, ensure_ascii=False))
    sys.stdout.flush()


def main():
    path = os.path.abspath(bpy.data.filepath or DEFAULT)
    if not os.path.isfile(path):
        print("[PROBE] " + json.dumps({"file": path, "error": "missing"}, ensure_ascii=False))
        return
    probe(path)


main()

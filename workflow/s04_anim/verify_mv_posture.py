# -*- coding: utf-8 -*-
"""几何级姿势验收：打开各 <Model>_MV.blend，在多个帧评估依赖图，
计算角色身体包围盒，硬判定「是否直立（未被横躺/翻转）」与「舞蹈是否真的在动」。

不依赖图片读取（PNG 在本环境不可读），纯几何数值证据。
用法: blender -b --python verify_mv_posture.py
"""
import bpy
import json
import os
import time
from mathutils import Vector

ROOT = r"d:\Project\VirtualStudio"
MODULEDIR = os.path.join(ROOT, "Assets", "mv", "pro")
LOG_DIR = os.path.join(ROOT, "Scripts", "MV", "..", "..", "Saved", "MV", "Log",
                     time.strftime("%Y%m%d"), "qa")
os.makedirs(LOG_DIR, exist_ok=True)

MODELS = {
    "Nikki": os.path.join(MODULEDIR, "lib", "char", "Nikki", "Nikki_MV.blend"),
    "WuWa": os.path.join(MODULEDIR, "lib", "char", "WuWa", "WuWa_MV.blend"),
    "HG_Abby": os.path.join(MODULEDIR, "lib", "char", "HumGen", "HG_Abby_MV.blend"),
    "SwordMaiden": os.path.join(MODULEDIR, "lib", "char", "SwordMaiden", "SwordMaiden_MV.blend"),
    "Naraka": os.path.join(MODULEDIR, "lib", "char", "Naraka", "Naraka_MV.blend"),
    "Aerith": os.path.join(MODULEDIR, "lib", "char", "FinalFantasy", "Aerith_MV.blend"),
}
FRAMES = [1, 1000, 2500, 5000]


def target_armature():
    arms = [o for o in bpy.data.objects
            if o.type == "ARMATURE" and len(o.data.bones) > 20]
    if not arms:
        return None
    # 选主骨架：优先「带舞蹈 action 且驱动物体可见网格」者（排除隐藏的源初音网格）
    def score(a):
        vis = [o for o in bpy.data.objects
               if o.type == "MESH" and not o.hide_render and o.parent is a]
        has_act = 1 if (a.animation_data and a.animation_data.action) else 0
        return (has_act, len(vis), len(a.data.bones))
    arms.sort(key=score, reverse=True)
    return arms[0]


def mesh_extent(o):
    """世界坐标下该 mesh 的三轴跨度（用于剔除非人形超大部件）。"""
    bb = o.bound_box
    pts = [o.matrix_world @ Vector(c) for c in bb]
    if not pts:
        return Vector((0, 0, 0))
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return hi - lo


def mesh_extent_eval(o, dg):
    """评估态（动画帧）下该 mesh 的世界三轴跨度。"""
    ev = o.evaluated_get(dg)
    me = ev.to_mesh()
    pts = [ev.matrix_world @ v.co for v in me.vertices]
    ev.to_mesh_clear()
    if not pts:
        return Vector((0, 0, 0))
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return hi - lo


def body_meshes(arm):
    # 只取「可见 + 绑在该骨架」的角色本体网格，排除隐藏的源初音 mesh；
    # 再剔除「评估态跨度 >10m」的部件（Mixamo 常带武器/辅助面，或因重定向炸开的单网格），
    # 避免包围盒被撑爆导致误判「横躺」。
    bpy.context.scene.frame_set(1)
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    cand, dropped = [], []
    for o in bpy.data.objects:
        if o.type != "MESH":
            continue
        if o.hide_render or o.hide_viewport:
            continue
        if o.parent is not arm:
            continue
        if o.name.startswith(("cs_", "CS_", "Bone_", "ctrl", "widget")):
            continue
        ext = mesh_extent_eval(o, dg)
        if max(ext) > 10:
            dropped.append([o.name, round(max(ext), 2)])
            continue
        cand.append(o)
    if not cand:  # 兜底：仍不重新纳入被剔除的超大网格（避免爆炸网格污染包围盒）
        cand = []
    return cand, dropped


def world_bbox(meshes):
    dg = bpy.context.evaluated_depsgraph_get()
    pts = []
    for o in meshes:
        ev = o.evaluated_get(dg)
        me = ev.to_mesh()
        for v in me.vertices:
            pts.append(ev.matrix_world @ v.co)
        ev.to_mesh_clear()
    if not pts:
        return None
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return lo, hi


def main():
    results = {}
    for key, path in MODELS.items():
        if not os.path.exists(path):
            results[key] = {"error": "missing %s" % path}
            continue
        bpy.ops.wm.open_mainfile(filepath=path)
        arm = target_armature()
        meshes, dropped = body_meshes(arm) if arm else ([], [])
        frames_info = {}
        z_spans, horiz_spans, root_z = [], [], []
        bpy.context.scene.frame_set(1)
        bpy.context.view_layer.update()
        for fr in FRAMES:
            bpy.context.scene.frame_set(fr)
            bpy.context.view_layer.update()
            bb = world_bbox(meshes)
            if not bb:
                frames_info[fr] = {"error": "no body bbox"}
                continue
            lo, hi = bb
            z = hi.z - lo.z
            x = hi.x - lo.x
            y = hi.y - lo.y
            z_spans.append(z)
            horiz_spans.append(max(x, y))
            if arm:
                root_z.append(round(arm.matrix_world.translation.z, 4))
            frames_info[fr] = {
                "bbox_min": [round(c, 4) for c in lo],
                "bbox_max": [round(c, 4) for c in hi],
                "z_span": round(z, 4),
                "x_span": round(x, 4),
                "y_span": round(y, 4),
            }
        # 直立比：高度 / 水平最大跨度，站立应明显 > 1
        avg_z = sum(z_spans) / len(z_spans) if z_spans else 0
        avg_h = sum(horiz_spans) / len(horiz_spans) if horiz_spans else 0
        upright_ratio = round(avg_z / avg_h, 3) if avg_h > 1e-6 else 0
        # 运动证据：帧1 vs 帧2500 的 bbox 顶点位移
        motion = None
        try:
            bpy.context.scene.frame_set(1)
            bpy.context.view_layer.update()
            dg0 = bpy.context.evaluated_depsgraph_get()
            p0 = []
            for o in meshes:
                ev = o.evaluated_get(dg0)
                me = ev.to_mesh()
                idx = [0, len(me.vertices) // 2, len(me.vertices) - 1]
                for i in idx:
                    p0.append(ev.matrix_world @ me.vertices[i].co)
                ev.to_mesh_clear()
            bpy.context.scene.frame_set(2500)
            bpy.context.view_layer.update()
            dg1 = bpy.context.evaluated_depsgraph_get()
            p1 = []
            for o in meshes:
                ev = o.evaluated_get(dg1)
                me = ev.to_mesh()
                idx = [0, len(me.vertices) // 2, len(me.vertices) - 1]
                for i in idx:
                    p1.append(ev.matrix_world @ me.vertices[i].co)
                ev.to_mesh_clear()
            if len(p0) == len(p1):
                motion = round(max(
                    sum(abs(p1[i][k] - p0[i][k]) for k in range(3))
                    for i in range(len(p0))), 5)
        except Exception as exc:
            motion = "ERR " + str(exc)[:160]

        lying = upright_ratio < 1.0 or avg_z < 1.0
        verdict = "PASS" if (not lying and isinstance(motion, (int, float)) and motion > 1e-3
                             and avg_z > 1.0) else "FAIL"
        results[key] = {
            "armature": arm.name if arm else None,
            "body_meshes": len(meshes),
            "body_meshes_dropped": dropped,
            "avg_height": round(avg_z, 4),
            "avg_horizontal": round(avg_h, 4),
            "upright_ratio": upright_ratio,
            "root_z_samples": root_z,
            "lying_down": lying,
            "motion_frame1_vs_2500": motion,
            "verdict": verdict,
            "frames": frames_info,
        }
        print("POSTURE", key, "h=%.3f" % avg_z, "ratio=%.3f" % upright_ratio,
              "motion=%s" % motion, verdict, flush=True)
    out = os.path.join(LOG_DIR, "mv_posture_verify.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    print("POSTURE_REPORT", out, flush=True)
    print("ALL_POSTURE_DONE", flush=True)


if __name__ == "__main__":
    main()

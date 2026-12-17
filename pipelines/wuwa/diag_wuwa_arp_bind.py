# -*- coding: utf-8 -*-
"""诊断 ARP 绑定产物：骨名 / 顶点组权重 / 静止绝对形状。

不判通过，只采集事实；判定由 verify_wuwa_arp_bind.py 做。
  blender.exe -b --python Scripts/MV/tools/diag_wuwa_arp_bind.py
"""
import bpy
import os
import sys
import json

OUT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__))))), "Assets", "mv", "role", "WuWa", "arp")  # <工程>/Assets/mv/role/WuWa/arp
BLEND = OUT_DIR + "/WuWa_arp_mmdsrc_fold.blend"  # wuwapipe.TRANSFER_BLEND
REPORT = OUT_DIR + "/wuwa_arp_bind_diag.json"

def _fail_hook(t, v, tb):
    sys.__excepthook__(t, v, tb)
    sys.stdout.flush()
    os._exit(1)


sys.excepthook = _fail_hook  # Blender -b 脚本异常默认 EXIT=0，必须强制非零

bpy.ops.wm.open_mainfile(filepath=BLEND)
rep = {"blend": BLEND}
rep["objects"] = [(o.name, o.type) for o in bpy.context.scene.objects]
meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
rigs = [o for o in bpy.context.scene.objects if o.type == "ARMATURE"]
mesh = max(meshes, key=lambda o: len(o.data.vertices))
rig = rigs[0] if rigs else None
rep["mesh"] = mesh.name
rep["mesh_matrix_world"] = [list(r) for r in mesh.matrix_world]
rep["modifiers"] = [(m.type, m.name, getattr(getattr(m, "object", None), "name", None))
                    for m in mesh.modifiers]
rep["verts"] = len(mesh.data.vertices)
rep["polys"] = len(mesh.data.polygons)
rep["materials"] = [m.name if m else None for m in mesh.data.materials]
rep["images"] = [i.name for i in bpy.data.images]
rep["vgroups_n"] = len(mesh.vertex_groups)
rep["vgroups"] = [g.name for g in mesh.vertex_groups]

if rig:
    rep["rig"] = rig.name
    rep["rig_matrix_world"] = [list(r) for r in rig.matrix_world]
    rep["bones_n"] = len(rig.data.bones)
    rep["bones_all"] = [b.name for b in rig.data.bones]
    rep["pose_bones_n"] = len(rig.pose.bones)
    rep["bone_collections"] = [c.name for c in rig.data.collections]
    for pb in rig.pose.bones:
        pb.matrix_basis.identity()
    bpy.context.view_layer.update()


def bbox(points):
    lo = [min(p[i] for p in points) for i in range(3)]
    hi = [max(p[i] for p in points) for i in range(3)]
    return {"min": [round(x, 6) for x in lo],
            "max": [round(x, 6) for x in hi],
            "dim": [round(hi[i] - lo[i], 6) for i in range(3)]}


rep["bbox_base"] = bbox([mesh.matrix_world @ v.co for v in mesh.data.vertices])
dg = bpy.context.evaluated_depsgraph_get()
ev = mesh.evaluated_get(dg)
em = ev.to_mesh()
rep["bbox_eval_rest"] = bbox([ev.matrix_world @ v.co for v in em.vertices])
rep["verts_eval"] = len(em.vertices)
ev.to_mesh_clear()

# 权重抽样：零权重顶点、平均影响骨数、最大影响骨数
step = max(1, len(mesh.data.vertices) // 4000)
zero = 0
tot = 0
sum_bones = 0
max_bones = 0
sum_w = 0.0
for vi in range(0, len(mesh.data.vertices), step):
    v = mesh.data.vertices[vi]
    n = len(v.groups)
    tot += 1
    if n == 0:
        zero += 1
    sum_bones += n
    max_bones = max(max_bones, n)
    sum_w += sum(g.weight for g in v.groups)
rep["weight_sample"] = {
    "n": tot, "zero_weight": zero, "avg_bones": round(sum_bones / max(tot, 1), 3),
    "max_bones": max_bones, "avg_weight_sum": round(sum_w / max(tot, 1), 4)}

with open(REPORT, "w", encoding="utf-8") as f:
    json.dump(rep, f, ensure_ascii=False, indent=2)

print("[ARP_DIAG] " + json.dumps({
    "mesh": rep["mesh"], "rig": rep.get("rig"), "bones": rep.get("bones_n"),
    "vgroups": rep["vgroups_n"], "verts": rep["verts"],
    "bbox_base": rep["bbox_base"], "bbox_eval_rest": rep["bbox_eval_rest"],
    "weight": rep["weight_sample"], "modifiers": rep["modifiers"]},
    ensure_ascii=False, default=str))
print("[ARP_DIAG] bones_first80=" + json.dumps(rep.get("bones_all", [])[:80], ensure_ascii=False))
print("[ARP_DIAG] vgroups_first80=" + json.dumps(rep["vgroups"][:80], ensure_ascii=False))
sys.stdout.flush()
os._exit(0)

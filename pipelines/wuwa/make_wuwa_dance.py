# -*- coding: utf-8 -*-
"""STATUS: FAILED_ROUTE（已证伪，保留作排查证据，禁止作为成品入口）。

WuWa 动画「零重定向」尝试：干净网格 + Paragon/Manny 原生骨架 + MMD 原始权重。
假设「MMD 42 组权重与 Paragon 骨名同名、rest 一致即可复用」**已被实测推翻**：
帧1 p99=4.28、鞋/头饰分离。根因是 MMD 权重按 MMD/网格比例制作，与 Manny 骨架
支点不匹配（hand_l x=47.8cm vs 网格手 28cm）。正解见 retarget_paragon_to_arp.py。

默认拒绝执行（wp.route_guard）；确需复现加 --force，且产物写到独立命名空间，
绝不覆盖 WuWa_MV_dance.blend / wuwa_dance_verify.json。

  blender.exe -b --python Scripts/MV/tools/make_wuwa_dance.py -- --force
"""
import bpy
import os
import sys
import json
import random
from collections import defaultdict
from mathutils import Vector
from mathutils.kdtree import KDTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wuwapipe as wp  # noqa: E402

wp.route_guard(wp.ROUTE_FAILED,
               "零重定向路线已证伪（帧1 p99=4.28），产物仅为排查证据")

ROOT = wp.ROOT
WUWA = wp.WUWA
PILOT = wp.PILOT
MESH_FBX = wp.MESH_FBX
PARAGON_FBX = wp.PARAGON_FBX
OUT_DIR = wp.OUT_DIR
OUT = os.path.join(WUWA, "WuWa_MV_dance_FAILEDROUTE.blend")
REPORT = os.path.join(OUT_DIR, "wuwa_dance_failedroute_verify.json")
MESH_NAME = "R2T1QianXiaMd20011_LOD0"
FRAMES = (1, 19, 37, 55, 73)
P99_LIMIT = 2.0
BBOX_RATIO_LIMIT = 2.5
MIN_W = 1e-4

rep = {"ok": False, "frames": list(FRAMES), "p99_limit": P99_LIMIT, "checks": []}


def finish(code, reason=""):
    rep["ok"] = code == 0
    if reason:
        rep["fail"] = reason
    with open(REPORT, "w", encoding="utf-8") as f:
        json.dump(rep, f, ensure_ascii=False, indent=2, default=str)
    print("[WUWA_DANCE] %s %s" % ("PASS" if code == 0 else "FAIL", reason))
    sys.stdout.flush()
    os._exit(code)


def hook(t, v, tb):
    sys.__excepthook__(t, v, tb)
    finish(1, "exception: %r" % (v,))


sys.excepthook = hook

# ---- 1. pilot 源权重 ----
bpy.ops.wm.open_mainfile(filepath=PILOT)
pm = bpy.data.objects.get(MESH_NAME)
if pm is None:
    finish(1, "pilot mesh missing")
src_names = [g.name for g in pm.vertex_groups]
src_pts = [pm.matrix_world @ v.co for v in pm.data.vertices]
src_w = []
for v in pm.data.vertices:
    d = {}
    for g in v.groups:
        if g.weight >= MIN_W:
            nm = src_names[g.group]
            d[nm] = d.get(nm, 0.0) + g.weight
    src_w.append(d)
rep["src_groups"] = src_names

# ---- 2. 清场 + 导入 Paragon FBX（带 Action）----
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o, do_unlink=True)
bpy.ops.import_scene.fbx(filepath=PARAGON_FBX)
arm = next(o for o in bpy.context.scene.objects if o.type == "ARMATURE")
rep["arm"] = arm.name
rep["arm_bones"] = len(arm.data.bones)
rep["arm_scale"] = [round(x, 5) for x in arm.matrix_world.to_scale()]
act = arm.animation_data.action if arm.animation_data else None
if act is None:
    finish(1, "Paragon action missing")
rep["action"] = act.name
rep["action_range"] = [round(x, 1) for x in act.frame_range]

# 清物体级 root motion（只删 data_path == "location" 的物体级轨道，保留骨级）
removed = 0
try:
    bag = act.layers[0].strips[0].channelbags[0]
    for fc in list(bag.fcurves):
        if fc.data_path == "location":
            bag.fcurves.remove(fc)
            removed += 1
except Exception as e:
    rep["root_motion_cleanup_err"] = repr(e)
rep["root_motion_fcurves_removed"] = removed
arm.location = (0, 0, 0)

# ---- 3. 导入干净网格 ----
bpy.ops.import_scene.fbx(filepath=MESH_FBX)
new_meshes = [o for o in bpy.context.scene.objects
              if o.type == "MESH" and o.name.startswith(MESH_NAME)]
if not new_meshes:
    finish(1, "clean mesh import failed")
mesh = new_meshes[0]
rep["mesh"] = mesh.name
rep["mesh_verts"] = len(mesh.data.vertices)
rep["mesh_matrix_world"] = [list(r) for r in mesh.matrix_world]
tgt_pts = [mesh.matrix_world @ v.co for v in mesh.data.vertices]
if len(tgt_pts) != len(src_pts):
    finish(1, "vertex count mismatch %d vs %d" % (len(tgt_pts), len(src_pts)))

# ---- 4. KD-tree 匹配 + 写回 42 组（与 Paragon 骨名同名）----
kd = KDTree(len(src_pts))
for i, p in enumerate(src_pts):
    kd.insert(p, i)
kd.balance()
match = []
max_d = 0.0
for p in tgt_pts:
    _c, i, d = kd.find(p)
    match.append(i)
    max_d = max(max_d, d)
rep["match_max_dist"] = round(max_d, 7)
if max_d > 0.01:
    finish(1, "weight source match too far: %.5f" % max_d)

mesh.vertex_groups.clear()
groups = {nm: mesh.vertex_groups.new(name=nm) for nm in src_names}
buckets = defaultdict(lambda: defaultdict(list))
for i, si in enumerate(match):
    s = sum(src_w[si].values())
    if s <= 0:
        buckets["pelvis"][1.0].append(i)
        continue
    for nm, val in src_w[si].items():
        q = round(val / s, 3)
        if q >= MIN_W:
            buckets[nm][q].append(i)
for nm, qd in buckets.items():
    for q, idxs in qd.items():
        groups[nm].add(idxs, q, "REPLACE")
rep["vgroups_written"] = len(buckets)

mod = mesh.modifiers.new(name="Armature", type="ARMATURE")
mod.object = arm
mesh.parent = None

# ---- 5. rest 基准与边样本 ----
for pb in arm.pose.bones:
    pb.matrix_basis.identity()
bpy.context.view_layer.update()
rest = [v.co.copy() for v in mesh.data.vertices]
edges = [(e.vertices[0], e.vertices[1]) for e in mesh.data.edges]
sample = edges[::max(1, len(edges) // 4000)][:4000]


def bbox(pos):
    lo = [min(p[i] for p in pos) for i in range(3)]
    hi = [max(p[i] for p in pos) for i in range(3)]
    return {"min": [round(x, 5) for x in lo],
            "max": [round(x, 5) for x in hi],
            "dim": [round(hi[i] - lo[i], 5) for i in range(3)]}


def edge_stats(pos):
    vals = []
    for a, b in sample:
        l0 = (rest[a] - rest[b]).length
        if l0 < 1e-7:
            continue
        vals.append((pos[a] - pos[b]).length / l0)
    vals.sort()
    n = len(vals)
    return {"med": round(vals[n // 2], 4),
            "p99": round(vals[int(n * 0.99)], 4),
            "max": round(vals[-1], 4)}


def evaluated(frame):
    bpy.context.scene.frame_set(frame)
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    dg.update()
    ev = mesh.evaluated_get(dg)
    return [v.co.copy() for v in ev.data.vertices]


bb_rest = bbox([mesh.matrix_world @ p for p in rest])
rep["bbox_rest"] = bb_rest
rep["st_rest"] = edge_stats(rest)

# ---- 负例自证 ----
rnd = random.Random(20261111)
sab = [p + Vector((rnd.uniform(-0.25, 0.25), rnd.uniform(-0.25, 0.25),
                   rnd.uniform(-0.25, 0.25))) for p in rest]
neg = edge_stats(sab)
rep["negative_control"] = neg
if neg["p99"] < P99_LIMIT:
    finish(1, "negative control NOT rejected (gate is constant PASS)")
rep["checks"].append({"name": "negative_control_rejected", "pass": True})

# ---- 6. 多帧验收 ----
sc = bpy.context.scene
sc.render.engine = "BLENDER_WORKBENCH"
sc.render.resolution_x = 700
sc.render.resolution_y = 900
sc.render.resolution_percentage = 100
sc.render.image_settings.file_format = "PNG"
sc.display.shading.light = "STUDIO"
sc.display.shading.color_type = "MATERIAL"
sc.display.shading.show_shadows = True
cd = bpy.data.cameras.new("DanceCheckCam")
cam = bpy.data.objects.new("DanceCheckCam", cd)
sc.collection.objects.link(cam)
sc.camera = cam
cd.type = "ORTHO"
cd.ortho_scale = 2.05
cam.location = (0.0, -3.0, 0.9)
cam.rotation_euler = (Vector((0, 0, 0.78)) - Vector(cam.location)).to_track_quat("-Z", "Y").to_euler()

rep["frames_data"] = {}
images = []
for fr in FRAMES:
    pos = evaluated(fr)
    st = edge_stats(pos)
    bb = bbox([mesh.matrix_world @ p for p in pos])
    disp = sorted((pos[i] - rest[i]).length for i in range(0, len(rest), 7))
    move = disp[len(disp) // 2]
    ok_p99 = st["p99"] < P99_LIMIT
    ok_bb = all(bb["dim"][i] / bb_rest["dim"][i] < BBOX_RATIO_LIMIT
                for i in range(3))
    ok_move = move > 1e-4
    rep["frames_data"][str(fr)] = {"edges": st, "bbox": bb,
                                   "move_median": round(move, 5),
                                   "p99_ok": ok_p99, "bbox_ok": ok_bb,
                                   "animated": ok_move}
    if not (ok_p99 and ok_bb and ok_move):
        p = os.path.join(OUT_DIR, "dance_f%d_BAD.png" % fr)
        sc.render.filepath = p
        bpy.ops.render.render(write_still=True)
        finish(1, "frame %d failed: p99=%s bbox=%s animated=%s"
               % (fr, st["p99"], bb["dim"], ok_move))
    p = os.path.join(OUT_DIR, "dance_f%d.png" % fr)
    sc.render.filepath = p
    bpy.ops.render.render(write_still=True)
    images.append(p)
rep["images"] = [p for p in images if os.path.isfile(p)]
if len(rep["images"]) != len(FRAMES):
    finish(1, "render images missing")
rep["checks"].append({"name": "all_frames_pass_gates", "pass": True})
rep["checks"].append({"name": "all_frames_rendered", "pass": True})

sc.frame_set(FRAMES[0])
bpy.ops.wm.save_as_mainfile(filepath=OUT)
rep["blend"] = OUT
rep["verdict"] = "PASS"
finish(0, json.dumps({
    "rest_p99": rep["st_rest"]["p99"],
    "frames": {k: v["edges"]["p99"] for k, v in rep["frames_data"].items()},
    "negative_p99": neg["p99"], "images": len(rep["images"])},
    ensure_ascii=False))

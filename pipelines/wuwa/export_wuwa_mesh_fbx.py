# -*- coding: utf-8 -*-
"""为 ARP 无头绑定准备 WuWa 纯网格 FBX（中间产物，不进 UE）。

从 WuWa_MV_meta_pilot.blend 取出唯一形状正确的静止 A-pose 网格：
  - 把 evaluated 静止形状烘焙成 base 顶点（去掉一切修改器影响）
  - 去掉骨架 / 顶点组 / 父级 / shape keys，只留裸网格 + 材质
  - 应用世界变换，得到 Z-up 站立、matrix_world=Identity 的网格
  - 导出 FBX（贴图内嵌），随后 read_factory_settings 清场并重新导入做往返校验

往返校验是硬门禁：FBX 往返若改变绝对包围盒/顶点数，直接非零退出，
避免后续 ARP 绑定在错误尺度/轴向的网格上跑出"看似成功"的假 PASS。

跑法：
  blender.exe -b --python Scripts/MV/tools/export_wuwa_mesh_fbx.py
"""
import bpy
import os
import sys
import json

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wuwapipe as wp  # noqa: E402
_WF = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                   "..", "..", "..", "..", "Assets", "mv", "workflow"))
if _WF not in sys.path:
    sys.path.insert(0, _WF)
import fbx_contract  # noqa: E402
FBX_UE_READY = True  # 契约门禁：final_ue 导出端必须模块级布尔字面量

FBX_UE_READY = False  # intermediate：仅喂 ARP 无头绑定，不直接进 UE

PILOT = wp.PILOT
OUT_DIR = wp.OUT_DIR
OUT_FBX = wp.MESH_FBX
REPORT = wp.REPORT_MESH
MESH_NAME = wp.MESH_NAME

os.makedirs(OUT_DIR, exist_ok=True)
# Run 装好 excepthook（Blender -b 脚本异常默认 exit 0），报告走 mv_report envelope
run = wp.Run("WUWA_MESH", REPORT, wp.ROUTE_ACTIVE, sources=[PILOT])
rep = run.payload                      # 所有 rep[...] 自动进 envelope payload
rep.update({"pilot": PILOT, "fbx": OUT_FBX, "fbx_ue_ready": FBX_UE_READY,
            "out": OUT_FBX})


def fail(reason):
    run.fail(reason)


bbox_of = wp.bbox_points


def world_points(obj, evaluated=False):
    if evaluated:
        dg = bpy.context.evaluated_depsgraph_get()
        ev = obj.evaluated_get(dg)
        m = ev.to_mesh()
        pts = [ev.matrix_world @ v.co for v in m.vertices]
        ev.to_mesh_clear()
        return pts
    return [obj.matrix_world @ v.co for v in obj.data.vertices]


sha256 = wp.sha256_file


bpy.ops.wm.open_mainfile(filepath=PILOT)
mesh = bpy.data.objects.get(MESH_NAME)
if mesh is None or mesh.type != "MESH":
    fail("mesh not found in pilot: %s" % MESH_NAME)

rep["objects_in_pilot"] = [o.name for o in bpy.data.objects]
rep["modifiers"] = [m.type + ":" + m.name for m in mesh.modifiers]
rep["vertex_groups"] = len(mesh.vertex_groups)
rep["shape_keys"] = (len(mesh.data.shape_keys.key_blocks)
                     if mesh.data.shape_keys else 0)
rep["materials"] = [m.name if m else None for m in mesh.data.materials]
rep["images"] = [i.name for i in bpy.data.images]
rep["mesh_matrix_world"] = [list(r) for r in mesh.matrix_world]

base_bb = bbox_of(world_points(mesh, evaluated=False))
eval_bb = bbox_of(world_points(mesh, evaluated=True))
rep["bbox_base"] = base_bb
rep["bbox_eval_rest"] = eval_bb
rep["verts_base"] = len(mesh.data.vertices)

# 静止形状基准取 evaluated（用户肉眼看到的正确 A-pose），烘焙成裸 base 网格
dg = bpy.context.evaluated_depsgraph_get()
ev = mesh.evaluated_get(dg)
baked = bpy.data.meshes.new_from_object(
    ev, preserve_all_data_layers=True, depsgraph=dg)
if baked is None or len(baked.vertices) == 0:
    fail("bake evaluated mesh failed")
old_mats = [m for m in mesh.data.materials]
mesh.data = baked
for i, m in enumerate(old_mats):
    if i < len(mesh.data.materials):
        mesh.data.materials[i] = m
    else:
        mesh.data.materials.append(m)
for m in list(mesh.modifiers):
    mesh.modifiers.remove(m)
mesh.vertex_groups.clear()
if mesh.data.shape_keys:
    while mesh.data.shape_keys.key_blocks:
        mesh.data.shape_keys.key_blocks.remove(mesh.data.shape_keys.key_blocks[0])
saved_mw = mesh.matrix_world.copy()
mesh.parent = None
mesh.matrix_world = saved_mw
for o in list(bpy.data.objects):
    if o != mesh:
        bpy.data.objects.remove(o, do_unlink=True)
bpy.ops.object.select_all(action="DESELECT")
mesh.select_set(True)
bpy.context.view_layer.objects.active = mesh
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

final_bb = bbox_of(world_points(mesh, evaluated=False))
rep["bbox_final"] = final_bb
rep["verts_final"] = len(mesh.data.vertices)
rep["polys_final"] = len(mesh.data.polygons)
for axis in range(3):
    if abs(final_bb["dim"][axis] - eval_bb["dim"][axis]) > 1e-3:
        fail("bake changed shape on axis %d: %s -> %s"
             % (axis, eval_bb["dim"], final_bb["dim"]))
if rep["verts_final"] != rep["verts_base"]:
    fail("bake changed vertex count: %d -> %d"
         % (rep["verts_base"], rep["verts_final"]))

kw = fbx_contract.apply(dict(
    filepath=OUT_FBX,
    use_selection=True,
    object_types={"MESH"},
    use_mesh_modifiers=False,
    bake_anim=False,
    global_scale=1.0,
    apply_unit_scale=True,
    add_leaf_bones=False,
    mesh_smooth_type="FACE",
    path_mode="COPY",
    embed_textures=True,
))
res = bpy.ops.export_scene.fbx(**kw)
run.op(res, "export_fbx")
run.artifact(OUT_FBX, "mesh_fbx")   # 必须本次新写，旧 FBX 不能冒充
rep["fbx_size"] = os.path.getsize(OUT_FBX)
rep["fbx_sha256"] = sha256(OUT_FBX)

# ---- 往返校验：真正清场后重新导入，不复用内存数据 ----
expected = final_bb
verts_expected = rep["verts_final"]
# 手动清场而非 read_factory_settings：后者会触发 ARP 插件的 load_pre handler，
# 在 --factory-startup 场景里抛 'Scene' has no attribute 'arp_debug_mode'（旧版
# 无 excepthook 时被静默吞掉，现在必须消除）。逐类删干净同样保证下面导入的是
# 磁盘 FBX，不复用内存里的网格/材质/贴图数据。
for _o in list(bpy.data.objects):
    bpy.data.objects.remove(_o, do_unlink=True)
for _m in list(bpy.data.meshes):
    bpy.data.meshes.remove(_m, do_unlink=True)
for _mat in list(bpy.data.materials):
    bpy.data.materials.remove(_mat, do_unlink=True)
for _img in list(bpy.data.images):
    if _img.name not in ("Render Result", "Viewer Node"):
        bpy.data.images.remove(_img, do_unlink=True)
run.op(bpy.ops.import_scene.fbx(filepath=OUT_FBX), "roundtrip_import_fbx")
imported = [o for o in bpy.context.scene.objects if o.type == "MESH"]
if not imported:
    fail("round-trip import produced no mesh")
imp = sorted(imported, key=lambda o: len(o.data.vertices), reverse=True)[0]
bb_rt = bbox_of(world_points(imp, evaluated=False))
rep["bbox_roundtrip"] = bb_rt
rep["verts_roundtrip"] = len(imp.data.vertices)
rep["materials_roundtrip"] = [m.name if m else None for m in imp.data.materials]
rep["images_roundtrip"] = [i.name for i in bpy.data.images]
if rep["verts_roundtrip"] != verts_expected:
    fail("round-trip vertex count mismatch: %d -> %d"
         % (verts_expected, rep["verts_roundtrip"]))
for axis in range(3):
    if abs(bb_rt["dim"][axis] - expected["dim"][axis]) > 1e-3:
        fail("round-trip changed bbox axis %d: %s -> %s"
             % (axis, expected["dim"], bb_rt["dim"]))
    for k in ("min", "max"):
        if abs(bb_rt[k][axis] - expected[k][axis]) > 2e-3:
            fail("round-trip shifted bbox %s[%d]: %s -> %s"
                 % (k, axis, expected[k], bb_rt[k]))

run.check("bake_shape_unchanged", True, rep["bbox_final"])
run.check("bake_vertex_count", True, rep["verts_final"])
run.check("roundtrip_vertex_count", True, rep["verts_roundtrip"])
run.check("roundtrip_bbox", True, bb_rt)
run.check("fbx_hash_recorded", bool(rep["fbx_sha256"]), rep["fbx_sha256"])
run.finish(True, json.dumps({
    "fbx": OUT_FBX, "verts": rep["verts_roundtrip"],
    "bbox": bb_rt, "size": rep["fbx_size"],
    "materials": len(rep["materials_roundtrip"]),
    "images": len(rep["images_roundtrip"])}, ensure_ascii=False))

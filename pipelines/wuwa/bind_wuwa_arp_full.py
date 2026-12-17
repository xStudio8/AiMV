# -*- coding: utf-8 -*-
"""WuWa 的 ARP 无头绑定（补齐全部 ref 骨版）。

与工程正式链路 Scripts/MV/vendor/cc5/arp_headless_bind.py 完全同一套 ARP 算子链，
只多一步：把正式 ref_map 没覆盖的 44 根 ref 骨（38 手指 + 6 脚部辅助）按各自
锚点（hand_ref / foot_ref）从 T-pose 到 A-pose 的刚体变换一起搬过去，再 match_to_rig。

根因（ARP 3.79.17 源码 auto_rig.py:24184-24245）：match_to_rig 用
fingers_align_dict 逐根 copy_bone_transforms(finger_ref, finger)；ref 骨没摆，
最终手指骨就停在 human.blend 预设的 T-pose 位置（本例 x=±0.57，网格 x 最大
0.34），自动蒙皮于是把头部/肩饰顶点吸到手指骨权重，摆骨时撕成尖刺。

  blender.exe -b --factory-startup --python Scripts/MV/pipelines/wuwa/bind_wuwa_arp_full.py
"""
import bpy
import os
import sys
import json
import addon_utils
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wuwapipe as wp  # noqa: E402

NAME = "WuWa_arp_full"
OUT_BLEND = wp.BIND_BLEND
OUT_FBX = wp.BIND_FBX
REPORT = wp.REPORT_BIND
MESH_NAME = wp.MESH_NAME
FBX = wp.MESH_FBX

# Run 先于其余 import 建立：异常钩子覆盖契约加载/模块导入期的失败；
# 报告走 mv_report envelope，上游必须先验（失败/旧报告不能当输入证据）。
run = wp.Run("ARP_FULL", REPORT, wp.ROUTE_ACTIVE,
             sources=[FBX, wp.REPORT_MESH])
rep = run.payload
rep.update({"name": NAME, "source": FBX, "out": OUT_BLEND})
mesh_report = run.require_upstream(wp.REPORT_MESH, "mesh_export")
rep["upstream_fbx_sha256"] = mesh_report.get("fbx_sha256")

_WF = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                   "..", "..", "..", "..", "MV", "workflow"))
if _WF not in sys.path:
    sys.path.insert(0, _WF)
import fbx_contract  # noqa: E402
FBX_UE_READY = True  # 契约门禁：final_ue 导出端必须模块级布尔字面量
from rig import export_isolation  # noqa: E402
from rig.joint_detect import detect_joints  # noqa: E402
from rig.arp import ref_map  # noqa: E402

# 该 FBX 只是链路内部对照产物，没有 consumer、不进 UE；声明 True 会与
# fbx_export_contract.json 的 final_ue 分级冲突（且 _debug 豁免不能补登记）。
FBX_UE_READY = False


def finish(code, reason=""):
    run.finish(code == 0, reason)

# 1. 启用 ARP（按实际启用的模块名判定，不用硬编码的模块名自报）
rep["arp_enabled"] = []
for m in addon_utils.modules():
    if "auto_rig" not in m.__name__.lower():
        continue
    if not addon_utils.check(m.__name__)[1]:
        addon_utils.enable(m.__name__, default_set=True, persistent=True)
    if addon_utils.check(m.__name__)[1]:
        rep["arp_enabled"].append(m.__name__)
run.check("arp_enabled", bool(rep["arp_enabled"]), rep["arp_enabled"])

# 2. 清场 + 导入纯网格
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o, do_unlink=True)
run.op(bpy.ops.import_scene.fbx(filepath=FBX), "import_mesh_fbx")
meshes = sorted([o for o in bpy.context.scene.objects if o.type == "MESH"],
                key=lambda o: len(o.data.polygons), reverse=True)
keep = meshes[0]
for o in meshes[1:]:
    bpy.data.objects.remove(o, do_unlink=True)
for o in [x for x in bpy.context.scene.objects if x.type == "ARMATURE"]:
    bpy.data.objects.remove(o, do_unlink=True)
bpy.ops.object.select_all(action="DESELECT")
keep.select_set(True)
bpy.context.view_layer.objects.active = keep
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
rep["mesh"] = keep.name
rep["polys"] = len(keep.data.polygons)

# 3. append_arp
res = bpy.ops.arp.append_arp(rig_preset="human")
if "FINISHED" not in res:
    finish(1, "append_arp returned %s" % str(res))
rig = next(o for o in bpy.context.scene.objects if o.type == "ARMATURE")
rep["append_arp"] = str(res)

# 4. 进入 EDIT，先记录所有 ref 骨的原始 matrix / length
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
ebs = rig.data.edit_bones
original = {b.name: (b.matrix.copy(), b.length) for b in ebs if "ref" in b.name}
mapped = set(ref_map.ref_names())
unmapped = [n for n in original if n not in mapped]
rep["ref_total"] = len(original)
rep["ref_mapped_by_ref_map"] = len(mapped)
rep["ref_unmapped"] = sorted(unmapped)

# 5. 关节检测 + 摆正式 21 根 ref 骨
jr = detect_joints(keep)
h = jr["bbox"]["h"]
rep["joints"] = {"confidence": jr["confidence"], "strategy": jr["fallback"]["strategy"],
                 "fallback": jr["fallback"]["used"], "bbox": jr["bbox"]}
inv = rig.matrix_world.inverted()


def to_local(v):
    q = inv @ Vector(v)
    return (q.x, q.y, q.z)


hit = miss = 0
for name, head, tail, mode, off in ref_map.iter_ref_bones(
        jr, to_local, h=h, aligned_roll=False):
    eb = ebs.get(name)
    if eb is None:
        miss += 1
        continue
    eb.head = head
    eb.tail = tail
    if mode in ("zero", "vertical"):
        eb.roll = 0
    else:
        try:
            eb.align_roll(Vector((0.0, 1.0, 0.0)))
        except Exception as exc:
            rep.setdefault("align_roll_failures", []).append([name, repr(exc)])
            eb.roll = 0
    if off:
        eb.roll += off
    hit += 1
rep["ref_map_hit"] = hit
rep["ref_map_miss"] = miss
if miss:
    finish(1, "ref_map missed %d bones" % miss)

# 6. 补齐未覆盖的 44 根 ref 骨：按 hand_ref / foot_ref 的刚体变换搬到 A-pose
FINGER_TOKENS = ("pinky", "ring", "middle", "index", "thumb")
FOOT_TOKENS = ("foot_bank", "foot_heel")
moved = {"fingers": 0, "foot_aux": 0, "skipped": []}
for side in (".l", ".r"):
    for anchor, kind in (("hand_ref" + side, "fingers"),
                         ("foot_ref" + side, "foot_aux")):
        eb_anchor = ebs.get(anchor)
        if eb_anchor is None or anchor not in original:
            moved["skipped"].append("anchor:" + anchor)
            continue
        old_anchor_m = original[anchor][0]
        M = eb_anchor.matrix @ old_anchor_m.inverted()
        M3 = M.to_3x3()
        for name in unmapped:
            if not name.endswith(side):
                continue
            if kind == "fingers" and not any(t in name for t in FINGER_TOKENS):
                continue
            if kind == "foot_aux" and not any(t in name for t in FOOT_TOKENS):
                continue
            fb = ebs.get(name)
            if fb is None:
                moved["skipped"].append("missing:" + name)
                continue
            old_m, old_len = original[name]
            fb.head = M @ old_m.translation
            fb.tail = M @ (old_m.translation + old_m.to_3x3() @ Vector((0, old_len, 0)))
            try:
                fb.align_roll(M3 @ (old_m.to_3x3() @ Vector((0, 0, 1))))
            except Exception as exc:
                rep.setdefault("align_roll_failures", []).append([name, repr(exc)])
            moved[kind] += 1
rep["ref_added"] = moved
if moved["fingers"] != 38 or moved["foot_aux"] != 6:
    finish(1, "ref补齐数量不对: %s" % moved)

# 记录摆完后手/手指 ref 的世界坐标，作为证据
rep["ref_after"] = {}
for n in ("hand_ref.l", "index1_base_ref.l", "pinky1_base_ref.l",
          "hand_ref.r", "index1_base_ref.r"):
    eb = ebs.get(n)
    if eb:
        rep["ref_after"][n] = [round(x, 4) for x in (rig.matrix_world @ eb.head)]
bpy.ops.object.mode_set(mode="OBJECT")

# 7. Match to Rig
bpy.ops.object.select_all(action="DESELECT")
rig.select_set(True)
bpy.context.view_layer.objects.active = rig
res = bpy.ops.arp.match_to_rig()
if "FINISHED" not in res:
    finish(1, "match_to_rig returned %s" % str(res))
rep["match_to_rig"] = str(res)

# 8. Bind
run.op(bpy.ops.object.mode_set(mode="OBJECT"), "mode_object_before_bind")
rig2 = next(o for o in bpy.context.scene.objects if o.type == "ARMATURE")
mesh2 = next(o for o in bpy.context.scene.objects if o.type == "MESH")
for o in bpy.context.scene.objects:
    o.select_set(False)
mesh2.select_set(True)
rig2.select_set(True)
bpy.context.view_layer.objects.active = rig2
res = bpy.ops.arp.bind_to_rig()
if "FINISHED" not in res:
    finish(1, "bind_to_rig returned %s" % str(res))
rep["bind_to_rig"] = str(res)
rep["bones_final"] = len(rig2.data.bones)
rep["vgroups_final"] = len(mesh2.vertex_groups)
rep["finger_head_range_final"] = None
fb = [b for b in rig2.data.bones
      if any(t in b.name for t in ("pinky1_base", "index1_base", "thumb1"))]
if fb:
    pts = [rig2.matrix_world @ b.head_local for b in fb]
    rep["finger_head_range_final"] = {
        "x": [round(min(p.x for p in pts), 4), round(max(p.x for p in pts), 4)],
        "z": [round(min(p.z for p in pts), 4), round(max(p.z for p in pts), 4)]}

# 9. UE 契约导出 + 保存 .blend
rig3 = next(o for o in bpy.context.scene.objects if o.type == "ARMATURE")
mesh3 = next(o for o in bpy.context.scene.objects if o.type == "MESH")
for o in bpy.context.scene.objects:
    o.select_set(False)
rig3.select_set(True)
mesh3.select_set(True)
bpy.context.view_layer.objects.active = rig3
before = export_isolation.snapshot(
    bpy.context.scene, active_name=bpy.context.view_layer.objects.active.name)
kw = fbx_contract.apply(dict(filepath=OUT_FBX, use_selection=True,
                             object_types={"ARMATURE", "MESH"}, bake_anim=False))
run.op(bpy.ops.export_scene.fbx(**kw), "export_fbx")
export_isolation.assert_unchanged(
    before, bpy.context.scene,
    active_name=bpy.context.view_layer.objects.active.name,
    ignore=("selection",))   # FBX 导出器选中对象是文档化副作用
art = export_isolation.verify_artifact(OUT_FBX)
rep["fbx_export"] = {"size": art["size"], "version": art["version"]}
run.op(bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND), "save_blend")
run.artifact(OUT_BLEND, "bound_blend")
run.artifact(OUT_FBX, "bound_fbx")
rep["blend"] = OUT_BLEND

fr = rep.get("finger_head_range_final")
run.check("finger_bones_within_mesh",
          fr is not None and max(abs(fr["x"][0]), abs(fr["x"][1])) < 0.40, fr)
run.check("all_44_ref_bones_placed",
          moved["fingers"] == 38 and moved["foot_aux"] == 6, moved)
run.check("align_roll_no_exception",
          not rep.get("align_roll_failures"), rep.get("align_roll_failures", []))
finish(0, json.dumps({"blend": OUT_BLEND, "bones": rep["bones_final"],
                      "finger_range": fr}, ensure_ascii=False))

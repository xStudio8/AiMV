# -*- coding: utf-8 -*-
"""ARP 重绑硬验收：绝对包围盒 + 边长比 p99 + 渲染图 + 常驻负例自证。

复核后重写（2026-11-12）修复的假 PASS 风险：
  * 报告改走 mv_report envelope；上游 wuwa_mesh_export.json 必须验 verdict/
    指纹/新鲜度，并复核其登记的 fbx_sha256 与磁盘 FBX 一致
  * 所有门禁集中在同一个 gate()，负例注入到**真实网格**再走 evaluated_get，
    而不是只对 edge_stats 传伪造数组自说自话
  * 新增「整体平移」负例（旧版能被 root motion / 刚体位移的 move_median 骗过）、
    「塌陷」负例；并要求摆骨 p99 > 1.05 以排除纯刚体运动
  * 全量边（159028 条）的绝对边长变化 abs_p99 作为短边鲁棒的补充判据；
    ratio max 只报告不判（MMD 亚毫米短边会放大）
  * 渲染图与算子返回值都要求本次新写 / FINISHED，旧图不能冒充
  * 清掉 rig / mesh 的残留 animation_data，避免旧 action 覆盖 matrix_basis

  blender.exe -b --python Scripts/MV/tools/verify_wuwa_arp_bind.py -- <blend>
"""
import bpy
import os
import sys
import json
import math
import random
from mathutils import Quaternion, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wuwapipe as wp  # noqa: E402

_argv = wp.parse_argv([wp.TRANSFER_BLEND])
BLEND = _argv[0]
STEM = os.path.splitext(os.path.basename(BLEND))[0]
OUT_DIR = wp.OUT_DIR
REPORT = os.path.join(OUT_DIR, STEM + "_verify.json")
MESH_NAME = wp.MESH_NAME

ABS_P99_LIMIT = wp.ABS_P99_LIMIT
MIN_SHAPE_P99 = wp.MIN_SHAPE_P99

run = wp.Run("ARP_VERIFY", REPORT, wp.ROUTE_ACTIVE,
             sources=[BLEND, wp.REPORT_MESH, wp.MESH_FBX])
rep = run.payload
rep.update({"blend": BLEND, "p99_limit": wp.P99_LIMIT,
            "abs_p99_limit": ABS_P99_LIMIT, "out": BLEND})

up = run.require_upstream(wp.REPORT_MESH, "mesh_export")
expected_bb = up.get("bbox_roundtrip")
expected_verts = up.get("verts_roundtrip")
expected_sha = up.get("fbx_sha256")
if not isinstance(expected_bb, dict) or not expected_verts or not expected_sha:
    run.fail("上游 mesh_export 报告缺 bbox_roundtrip / verts_roundtrip / fbx_sha256")
disk_sha = wp.sha256_file(wp.MESH_FBX)
run.check("upstream_fbx_hash_matches_disk", disk_sha == expected_sha,
          "%s vs %s" % (disk_sha[:16], str(expected_sha)[:16]))

bpy.ops.wm.open_mainfile(filepath=BLEND)
mesh, rig = wp.require_mesh_and_rig(MESH_NAME)
rep["rig"] = rig.name
rep["bones_n"] = len(rig.data.bones)
if mesh.data.shape_keys:
    run.fail("绑定产物不应带 shape keys（会影响静止形状判定）")
# 残留 action 会覆盖 matrix_basis，制造「整体位移 = 动画生效」的假 PASS
rig.animation_data_clear()
mesh.animation_data_clear()

n_con = 0
for pb in rig.pose.bones:
    for c in pb.constraints:
        c.mute = True
        n_con += 1
    pb.matrix_basis.identity()
rep["constraints_muted"] = n_con
bpy.context.view_layer.update()

rest = [v.co.copy() for v in mesh.data.vertices]
edges = [(e.vertices[0], e.vertices[1]) for e in mesh.data.edges]
rep["edge_sample"] = min(wp.EDGE_SAMPLE, len(edges))
rep["edges_total"] = len(edges)


def evaluated_positions():
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    dg.update()
    ev = mesh.evaluated_get(dg)
    return [v.co.copy() for v in ev.data.vertices]


def gate(pos_rest_eval, pos_swing, detail=False):
    """唯一的门禁实现：真实数据与注入负例都走这里。返回 (ok, info)。"""
    reasons = []
    bb_rest = wp.world_bbox(mesh.matrix_world, pos_rest_eval)
    st_rest = wp.edge_stats(rest, edges, pos_rest_eval)
    bb_swing = wp.world_bbox(mesh.matrix_world, pos_swing)
    st_swing = wp.edge_stats(rest, edges, pos_swing)
    st_full = wp.edge_stats(rest, edges, pos_swing, full=True)

    if len(pos_rest_eval) != expected_verts:
        reasons.append("顶点数 %d != 上游 %s" % (len(pos_rest_eval), expected_verts))
    for axis in range(3):
        for key in ("min", "max", "dim"):
            if abs(bb_rest[key][axis] - expected_bb[key][axis]) > 1e-3:
                reasons.append("静止 bbox %s[%d] 偏离上游" % (key, axis))
                break
    if not (0.98 <= (st_rest["p99"] or 0) <= 1.05):
        reasons.append("静止 p99=%s 异常" % st_rest["p99"])
    disp = sorted((pos_swing[i] - rest[i]).length
                  for i in range(0, len(rest), 7))
    move_med = disp[len(disp) // 2]
    if move_med <= wp.MOVE_MIN:
        reasons.append("网格没动（假绑定）: median=%g" % move_med)
    # 整体平移/旋转会满足 move_median，但边长比恒为 1 —— 必须排除
    if (st_swing["p99"] or 0) <= MIN_SHAPE_P99:
        reasons.append("只有刚体运动，没有真实形变: p99=%s" % st_swing["p99"])
    if (st_swing["p99"] or 99) >= wp.P99_LIMIT:
        reasons.append("抽样 p99=%s >= %s" % (st_swing["p99"], wp.P99_LIMIT))
    if (st_full["abs_p99"] or 99) >= ABS_P99_LIMIT:
        reasons.append("全量 abs_p99=%s >= %s" % (st_full["abs_p99"], ABS_P99_LIMIT))
    if not wp.bbox_ratio_ok(bb_swing, bb_rest):
        reasons.append("摆骨 bbox 越界: %s" % bb_swing["dim"])

    info = {"rest_bbox": bb_rest, "rest_edges": st_rest,
            "swing_bbox": bb_swing, "swing_edges": st_swing,
            "swing_full_edges": st_full, "move_median": round(move_med, 6),
            "reasons": reasons}
    return (not reasons), (info if detail else reasons)


# ---- 常驻负例自证：注入到真实网格，经过 depsgraph / armature 再走同一个 gate ----
saved_co = [v.co.copy() for v in mesh.data.vertices]
neg_results = {}
rnd = random.Random(wp.NEGATIVE_SEED)


def inject(kind):
    for i, v in enumerate(mesh.data.vertices):
        if kind == "tear":
            v.co = saved_co[i] + (Vector((rnd.uniform(-0.25, 0.25),
                                          rnd.uniform(-0.25, 0.25),
                                          rnd.uniform(-0.25, 0.25)))
                                  if i % 7 == 0 else Vector((0, 0, 0)))
        elif kind == "translate":
            v.co = saved_co[i] + Vector((0.30, 0.0, 0.0))
        elif kind == "collapse":
            v.co = saved_co[i] * 0.2
    mesh.data.update()
    p = evaluated_positions()
    ok, why = gate(p, p, detail=True)
    return {"accepted": ok, "reasons": why["reasons"][:4],
            "p99": why["swing_edges"]["p99"],
            "abs_p99": why["swing_full_edges"]["abs_p99"]}


for kind in ("tear", "translate", "collapse"):
    neg_results[kind] = inject(kind)
    run.negative_control(neg_results[kind]["accepted"], "negative_" + kind + "_rejected")
for i, v in enumerate(mesh.data.vertices):
    v.co = saved_co[i]
mesh.data.update()
bpy.context.view_layer.update()
rep["negative_controls"] = neg_results

# ---- 真实静止 / 摆骨数据 ----
pos_rest = evaluated_positions()
applied = []
for bn, axis, deg in wp.SWING:
    pb = rig.pose.bones.get(bn)
    if pb is None:
        run.fail("摆骨缺失: %s" % bn)
    pb.rotation_mode = "QUATERNION"
    pb.rotation_quaternion = Quaternion(axis, math.radians(deg))
    applied.append(bn)
rep["swing_bones"] = applied
pos_swing = evaluated_positions()
ok, info = gate(pos_rest, pos_swing, detail=True)
rep["verification"] = info
if not ok:
    run.fail("三件套验收未通过: %s" % "; ".join(info["reasons"][:3]))
run.check("gate_all_pass", True, info["swing_edges"]["p99"])

# ---- 渲染图：算子 FINISHED + 本次新写 ----
sc = bpy.context.scene
cam, _ = wp.render_camera(sc, "ArpVerifyCam")
images = []
for label, loc in (("front", wp.CAM_FRONT), ("threeq", wp.CAM_THREEQ)):
    images.append(wp.render_view(
        run, sc, cam, os.path.join(OUT_DIR, STEM + "_swing_%s.png" % label), loc))
for pb in rig.pose.bones:
    pb.matrix_basis.identity()
bpy.context.view_layer.update()
for label, loc in (("front", wp.CAM_FRONT), ("threeq", wp.CAM_THREEQ)):
    images.append(wp.render_view(
        run, sc, cam, os.path.join(OUT_DIR, STEM + "_rest_%s.png" % label), loc))
rep["images"] = images
run.check("four_render_images", len(images) == 4, len(images))

run.finish(True, json.dumps({
    "rest_p99": info["rest_edges"]["p99"],
    "swing_p99": info["swing_edges"]["p99"],
    "swing_abs_p99": info["swing_full_edges"]["abs_p99"],
    "move_median": info["move_median"],
    "negative": {k: v["accepted"] for k, v in neg_results.items()},
    "images": len(images)}, ensure_ascii=False))

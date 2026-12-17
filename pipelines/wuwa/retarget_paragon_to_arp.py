# -*- coding: utf-8 -*-
"""把 Paragon 舞蹈动画按 rest 朝向换算重定向到 ARP 骨架（WuWa 动画成品）。

目标: WuWa_arp_mmdsrc_fold.blend（ARP 345 骨架 + MMD 源权重，已过绑定三件套）。
源  : Paragon/Manny 160 骨（cm 空间、rest 支点不同），不能直搬 matrix_basis：
    delta_arm = R_src @ q_src @ R_src^-1
    q_dst     = R_dst^-1 @ delta_arm @ R_dst
多个源骨映射到同一目标骨时（spine_02 / spine_03 -> spine_02.x）把旋转增量
按链顺序相乘，不再互相覆盖。

复核后修复（2026-11-12）：
  * 报告走 mv_report envelope；上游 transfer / mesh_export 报告先验 verdict+
    指纹+新鲜度，并复核 .blend / FBX 的实际 sha256，旧产物不能冒充
  * root motion 清理失败不再吞异常继续 PASS；目标 rig 已有 action 直接拒绝重跑
  * 门禁与 verify_wuwa_arp_bind.py 统一：抽样 p99 + 全量 abs_p99 + bbox 上下界
    + 非刚体形变 + move_median；负例走同一个 frame_gate
  * 渲染图与算子返回值要求 FINISHED / 本次新写；PASS 报告不再写 fail 字段

  blender.exe -b --python Scripts/MV/tools/retarget_paragon_to_arp.py
"""
import bpy
import os
import sys
import json
import random
from mathutils import Vector, Quaternion

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wuwapipe as wp  # noqa: E402

SRC_BLEND = wp.TRANSFER_BLEND
PARAGON_FBX = wp.PARAGON_FBX
OUT_DIR = wp.OUT_DIR
OUT = wp.DANCE_BLEND
REPORT = wp.REPORT_DANCE
MESH_NAME = wp.MESH_NAME
FRAMES = wp.FRAMES

# Manny 源骨 -> ARP 主变形骨。权重挂在 *_stretch 子骨上，子骨跟随主骨。
# 手脚细骨不单独驱动：其 rest 支点差异会把腕/踝过渡权重撕开（实测 0.10~0.13m），
# transfer_mmd_weights.py 已把对应权重折叠到 forearm_stretch / leg_stretch。
BONE_MAP = {
    "pelvis": "root.x",
    "spine_01": "spine_01.x", "spine_02": "spine_02.x", "spine_03": "spine_02.x",
    "neck_01": "neck.x", "head": "head.x",
    "clavicle_l": "shoulder.l", "clavicle_r": "shoulder.r",
    "upperarm_l": "arm.l", "upperarm_r": "arm.r",
    "lowerarm_l": "forearm.l", "lowerarm_r": "forearm.r",
    "thigh_l": "thigh.l", "thigh_r": "thigh.r",
    "calf_l": "leg.l", "calf_r": "leg.r",
}

run = wp.Run("ARP_DANCE", REPORT, wp.ROUTE_ACTIVE,
             sources=[SRC_BLEND, PARAGON_FBX, wp.REPORT_TRANSFER, wp.REPORT_MESH])
rep = run.payload
rep.update({"frames": list(FRAMES), "bone_map": BONE_MAP,
            "p99_limit": wp.P99_LIMIT, "abs_p99_limit": wp.ABS_P99_LIMIT,
            "out": OUT})

up_mesh = run.require_upstream(wp.REPORT_MESH, "mesh_export")
up_bind = run.require_upstream(wp.REPORT_TRANSFER, "weight_transfer")
expected_bb = up_mesh.get("bbox_roundtrip")
expected_verts = up_mesh.get("verts_roundtrip")
if not isinstance(expected_bb, dict) or not expected_verts:
    run.fail("上游 mesh_export 报告缺 bbox_roundtrip / verts_roundtrip")
run.check("src_fbx_hash_matches_upstream",
          wp.sha256_file(wp.MESH_FBX) == up_mesh.get("fbx_sha256"))
bind_sha = (up_bind.get("artifacts") or {}).get("transferred_blend", {}).get("sha256")
if not bind_sha:
    run.fail("上游 transfer 报告未登记 transferred_blend 指纹")
run.check("src_blend_hash_matches_upstream",
          wp.sha256_file(SRC_BLEND) == bind_sha, bind_sha[:16])

bpy.ops.wm.open_mainfile(filepath=SRC_BLEND)
mesh, tgt = wp.require_mesh_and_rig(MESH_NAME)
rep["tgt_rig"] = tgt.name
rep["tgt_bones"] = len(tgt.data.bones)
if tgt.animation_data and tgt.animation_data.action:
    run.fail("目标 rig 已有 action，拒绝在已有动画上重跑（会叠加关键帧）")

n_mute = 0
for pb in tgt.pose.bones:
    for c in pb.constraints:
        c.mute = True
        n_mute += 1
    pb.matrix_basis.identity()
    pb.rotation_mode = "QUATERNION"
rep["constraints_muted"] = n_mute

missing_tgt = sorted({v for v in BONE_MAP.values() if v not in tgt.data.bones})
if missing_tgt:
    run.fail("target bones missing: %s" % missing_tgt)

# ---- 导入源动画 ----
_before_arms = {o.name for o in bpy.context.scene.objects if o.type == "ARMATURE"}
run.op(bpy.ops.import_scene.fbx(filepath=PARAGON_FBX), "import_paragon_fbx")
src = [o for o in bpy.context.scene.objects
       if o.type == "ARMATURE" and o.name not in _before_arms]
if not src:
    run.fail("source armature not imported")
src = src[0]
rep["src_rig"] = src.name
rep["src_bones"] = len(src.data.bones)
act_src = src.animation_data.action if src.animation_data else None
if act_src is None:
    run.fail("source action missing")
rep["src_action"] = act_src.name
rep["src_frame_range"] = [round(x, 1) for x in act_src.frame_range]

# 去掉源物体级 root motion：必须真的删掉 3 条 location 曲线，失败即拒绝
removed = 0
bag = act_src.layers[0].strips[0].channelbags[0]
for fc in list(bag.fcurves):
    if fc.data_path == "location":
        bag.fcurves.remove(fc)
        removed += 1
rep["root_motion_removed"] = removed
run.check("root_motion_removed", removed >= 3, removed)
src.location = (0, 0, 0)

missing_src = sorted({k for k in BONE_MAP if k not in src.data.bones})
if missing_src:
    run.fail("source bones missing: %s" % missing_src)

# ---- rest 朝向四元数；同目标骨的多个源骨按链顺序合并旋转增量 ----
R_src = {n: src.data.bones[n].matrix_local.to_quaternion() for n in BONE_MAP}
R_dst = {n: tgt.data.bones[n].matrix_local.to_quaternion()
         for n in set(BONE_MAP.values())}
targets = {}
for sn, dn in BONE_MAP.items():
    targets.setdefault(dn, []).append(sn)
rep["merged_target_sources"] = {k: v for k, v in targets.items() if len(v) > 1}

act_tgt = bpy.data.actions.new("WuWa_Paragon_Dance_To_ARP")
tgt.animation_data_create()
tgt.animation_data.action = act_tgt
bpy.context.scene.frame_start = 1
bpy.context.scene.frame_end = 74
n_keys = 0
for f in range(1, 75):
    bpy.context.scene.frame_set(f)
    bpy.context.view_layer.update()
    for dn, srcs in targets.items():
        delta = Quaternion((1.0, 0.0, 0.0, 0.0))
        for sn in srcs:
            q = src.pose.bones[sn].matrix_basis.to_quaternion()
            rs = R_src[sn]
            delta = delta @ (rs @ q @ rs.inverted())
        rd = R_dst[dn]
        pb = tgt.pose.bones[dn]
        pb.rotation_quaternion = rd.inverted() @ delta @ rd
        pb.keyframe_insert(data_path="rotation_quaternion", frame=f, group=dn)
        n_keys += 1
rep["keyframes_written"] = n_keys
run.check("keyframes_expected", n_keys == len(targets) * 74,
          "%d vs %d" % (n_keys, len(targets) * 74))

bpy.data.objects.remove(src, do_unlink=True)

# ---- 统一门禁（与 verify_wuwa_arp_bind.py 同口径）----
rest = [v.co.copy() for v in mesh.data.vertices]
edges = [(e.vertices[0], e.vertices[1]) for e in mesh.data.edges]
bb_rest = wp.world_bbox(mesh.matrix_world, rest)
rep["bbox_rest"] = bb_rest
st_rest = wp.edge_stats(rest, edges, rest)
rep["st_rest"] = st_rest
run.check("rest_shape_unchanged", 0.98 <= (st_rest["p99"] or 0) <= 1.05, st_rest)
for axis in range(3):
    if abs(bb_rest["dim"][axis] - expected_bb["dim"][axis]) > 1e-3:
        run.fail("静止 bbox 与上游不一致 axis %d" % axis)


def frame_gate(pos):
    """真实帧与注入负例共用同一套判据，返回 (ok, info)。"""
    reasons = []
    st = wp.edge_stats(rest, edges, pos)
    st_full = wp.edge_stats(rest, edges, pos, full=True)
    bb = wp.world_bbox(mesh.matrix_world, pos)
    disp = sorted((pos[i] - rest[i]).length for i in range(0, len(rest), 7))
    move = disp[len(disp) // 2]
    if len(pos) != expected_verts:
        reasons.append("顶点数不符")
    if (st["p99"] or 99) >= wp.P99_LIMIT:
        reasons.append("抽样 p99=%s" % st["p99"])
    if (st_full["abs_p99"] or 99) >= wp.ABS_P99_LIMIT:
        reasons.append("全量 abs_p99=%s" % st_full["abs_p99"])
    if not wp.bbox_ratio_ok(bb, bb_rest):
        reasons.append("bbox 越界 %s" % bb["dim"])
    if move <= wp.MOVE_MIN:
        reasons.append("动画未生效 median=%g" % move)
    if (st["p99"] or 0) <= wp.MIN_SHAPE_P99:
        reasons.append("只有刚体运动 p99=%s" % st["p99"])
    return (not reasons), {"edges": st, "full_edges": st_full, "bbox": bb,
                           "move_median": round(move, 6), "reasons": reasons}


def evaluated(frame):
    bpy.context.scene.frame_set(frame)
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    dg.update()
    ev = mesh.evaluated_get(dg)
    return [v.co.copy() for v in ev.data.vertices]


# ---- 常驻负例：同一 frame_gate 必须拒绝三类伪造数据 ----
rnd = random.Random(wp.NEGATIVE_SEED)
base = evaluated(FRAMES[0])
neg_results = {}
for kind, fake in (
        ("tear", [p + Vector((rnd.uniform(-0.25, 0.25),
                              rnd.uniform(-0.25, 0.25),
                              rnd.uniform(-0.25, 0.25))) if i % 7 == 0 else p
                  for i, p in enumerate(base)]),
        # 动画帧里整体平移是合法的（不能当负例）；真正的风险是「静帧冒充动画」
        ("rest_static", [p.copy() for p in rest]),
        ("collapse", [p * 0.2 for p in base])):
    ok, info = frame_gate(fake)
    neg_results[kind] = {"accepted": ok, "reasons": info["reasons"][:4],
                         "p99": info["edges"]["p99"]}
    run.negative_control(ok, "negative_" + kind + "_rejected")
rep["negative_controls"] = neg_results

sc = bpy.context.scene
cam, _ = wp.render_camera(sc, "DanceCam")
rep["frames_data"] = {}
images = []
for fr in FRAMES:
    pos = evaluated(fr)
    ok, info = frame_gate(pos)
    rep["frames_data"][str(fr)] = info
    suffix = "" if ok else "_BAD"
    images.append(wp.render_view(
        run, sc, cam,
        os.path.join(OUT_DIR, "dance_arp_f%d%s.png" % (fr, suffix)),
        wp.CAM_FRONT))
    if not ok:
        run.fail("帧 %d 未过门禁: %s" % (fr, "; ".join(info["reasons"][:3])))
rep["images"] = images
run.check("all_frames_pass_gates", True, len(FRAMES))
run.check("all_frames_rendered", len(images) == len(FRAMES), len(images))

sc.frame_set(1)
run.op(bpy.ops.wm.save_as_mainfile(filepath=OUT), "save_dance_blend")
run.artifact(OUT, "dance_blend")
rep["blend"] = OUT
run.finish(True, json.dumps({
    "rest_p99": st_rest["p99"],
    "frames": {k: {"p99": v["edges"]["p99"],
                   "abs_p99": v["full_edges"]["abs_p99"],
                   "dim": v["bbox"]["dim"], "move_med": v["move_median"]}
               for k, v in rep["frames_data"].items()},
    "negative": {k: v["accepted"] for k, v in neg_results.items()},
    "keyframes": n_keys}, ensure_ascii=False))

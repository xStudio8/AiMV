# -*- coding: utf-8 -*-
"""WuWa 正解：把 MMD 原始蒙皮权重按语义转移到 ARP 生成的（与网格比例一致的）骨架。

ARP 自动蒙皮在 MMD 多部件网格上把裙摆/袖子/头饰的相邻顶点分给不同骨，
摆骨即撕裂；而 MMD 源权重是模型师逐部件调好的（42 组、零权重 0、权重和 1.0）。
骨架由 ARP 链路生成（比例/位置与真实网格一致），权重由 MMD 源转移，二者互补。

顶点不严格逐点对齐（烘焙 evaluated 形状使 714 个顶点偏移最多 3.7mm），
故用 KD-tree 按世界坐标最近邻匹配源顶点，再按 42→67 语义映射表转移。

  blender.exe -b --python Scripts/MV/tools/transfer_mmd_weights.py
"""
import bpy
import os
import sys
import json

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wuwapipe as wp  # noqa: E402

PILOT = wp.PILOT
SRC_BLEND = wp.BIND_BLEND
OUT = wp.TRANSFER_BLEND
REPORT = wp.REPORT_TRANSFER
MESH_NAME = wp.MESH_NAME

MAP = {
    "head": "head.x",
    "neck_01": "neck.x",
    "spine_03": "spine_02.x", "spine_02": "spine_02.x",
    "spine_01": "spine_01.x", "pelvis": "root.x",
    "clavicle_l": "shoulder.l", "clavicle_r": "shoulder.r",
    "upperarm_l": "arm_stretch.l", "upperarm_r": "arm_stretch.r",
    "lowerarm_l": "forearm_stretch.l", "lowerarm_r": "forearm_stretch.r",
    "hand_l": "forearm_stretch.l", "hand_r": "forearm_stretch.r",
    "thigh_l": "thigh_stretch.l", "thigh_r": "thigh_stretch.r",
    "calf_l": "leg_stretch.l", "calf_r": "leg_stretch.r",
    "foot_l": "leg_stretch.l", "foot_r": "leg_stretch.r",
    # 手指/掌骨全部并入 forearm_stretch，脚与脚趾并入 leg_stretch：动画重定向
    # 只驱动主骨，ARP 的 hand.l 骨受内部 IK/scale_fix 链影响会与前臂产生约 0.13m
    # 相对位移，腕部过渡权重因此撕裂。折叠后手随前臂刚性运动（无独立
    # 手指/手腕动画，远镜头舞蹈无视觉损失）。
    "ball_l": "leg_stretch.l", "ball_r": "leg_stretch.r",
    "pinky_metacarpal_l": "forearm_stretch.l", "pinky_metacarpal_r": "forearm_stretch.r",
    "pinky_01_l": "forearm_stretch.l", "pinky_01_r": "forearm_stretch.r",
    "ring_metacarpal_l": "forearm_stretch.l", "ring_metacarpal_r": "forearm_stretch.r",
    "ring_01_l": "forearm_stretch.l", "ring_01_r": "forearm_stretch.r",
    "middle_metacarpal_l": "forearm_stretch.l", "middle_metacarpal_r": "forearm_stretch.r",
    "middle_01_l": "forearm_stretch.l", "middle_01_r": "forearm_stretch.r",
    "index_metacarpal_l": "forearm_stretch.l", "index_metacarpal_r": "forearm_stretch.r",
    "index_01_l": "forearm_stretch.l", "index_01_r": "forearm_stretch.r",
    "thumb_01_l": "forearm_stretch.l", "thumb_01_r": "forearm_stretch.r",
    "thumb_02_l": "forearm_stretch.l", "thumb_02_r": "forearm_stretch.r",
}
MIN_W = wp.MIN_W
run = wp.Run("WEIGHT_XFER", REPORT, wp.ROUTE_ACTIVE,
             sources=[PILOT, SRC_BLEND, wp.REPORT_BIND])
rep = run.payload
rep.update({"pilot": PILOT, "src_blend": SRC_BLEND, "out": OUT,
            "map_size": len(MAP)})
bind_report = run.require_upstream(wp.REPORT_BIND, "arp_bind")
rep["upstream_bind_bones"] = bind_report.get("bones_final")


def finish(code, reason=""):
    run.finish(code == 0, reason)

# ---- 1. 读 MMD 源权重（世界坐标 + 按组名的权重向量）----
bpy.ops.wm.open_mainfile(filepath=PILOT)
m = bpy.data.objects.get(MESH_NAME)
if m is None:
    finish(1, "pilot mesh missing")
src_names = [g.name for g in m.vertex_groups]
src_pts = [m.matrix_world @ v.co for v in m.data.vertices]
src_w = []
for v in m.data.vertices:
    d = {}
    for g in v.groups:
        nm = src_names[g.group]
        if g.weight >= MIN_W:
            d[nm] = d.get(nm, 0.0) + g.weight
    src_w.append(d)
rep["src_groups"] = src_names
rep["src_verts"] = len(src_pts)
unmapped = sorted({nm for d in src_w for nm in d if nm not in MAP})
rep["unmapped_src_groups"] = unmapped
if unmapped:
    finish(1, "unmapped MMD groups: %s" % unmapped)

# ---- 2. 读 ARP 目标网格 ----
bpy.ops.wm.open_mainfile(filepath=SRC_BLEND)
t = bpy.data.objects.get(MESH_NAME)
if t is None:
    finish(1, "ARP mesh missing")
tgt_names = [g.name for g in t.vertex_groups]
missing_tgt = sorted({v for v in MAP.values() if v not in tgt_names})
rep["missing_arp_groups"] = missing_tgt
if missing_tgt:
    finish(1, "ARP target groups missing: %s" % missing_tgt)
tgt_pts = [t.matrix_world @ v.co for v in t.data.vertices]
rep["tgt_verts"] = len(tgt_pts)
if len(tgt_pts) != len(src_pts):
    finish(1, "vertex count mismatch %d vs %d" % (len(tgt_pts), len(src_pts)))

# ---- 3. KD-tree 最近邻匹配（共享实现：距离统计 + 硬上界）----
try:
    match_idx, match_stats = wp.kd_match(src_pts, tgt_pts)
except ValueError as exc:
    finish(1, str(exc))
rep["match"] = match_stats
run.check("kd_match_distance",
          match_stats["max_dist"] <= wp.MATCH_MAX_DIST, match_stats)

# ---- 4. 转移 + 归一化 ----
weights = []
zero = 0
for j in range(len(tgt_pts)):
    w = {}
    for nm, val in src_w[match_idx[j]].items():
        tgt = MAP[nm]
        w[tgt] = w.get(tgt, 0.0) + val
    s = sum(w.values())
    if s <= 0:
        zero += 1
        w = {"root.x": 1.0}
        s = 1.0
    weights.append({k: v / s for k, v in w.items()})
rep["zero_weight_verts"] = zero
if zero:
    finish(1, "%d vertices got zero weight" % zero)

# ---- 5. 批量写回（共享实现：全量而非抽样复核权重和与零权重）----
wr = wp.write_weight_groups(t, weights, tgt_names, MIN_W)
rep["weight_writeback"] = wr
run.check("weight_sum_all_vertices",
          wr["bad_weight_sum"] == 0, wr["bad_weight_sum_sample"])
run.check("no_zero_weight_vertices", wr["zero_weight"] == 0, wr["zero_weight"])

run.op(bpy.ops.wm.save_as_mainfile(filepath=OUT), "save_blend")
run.artifact(OUT, "transferred_blend")
rep["saved_size"] = os.path.getsize(OUT)
run.check("no_unmapped_src_groups", not unmapped, unmapped)
run.check("all_target_groups_exist", not missing_tgt, missing_tgt)
run.check("vertex_count_matches", len(tgt_pts) == len(src_pts), len(tgt_pts))
finish(0, json.dumps({"out": OUT, "verts": len(tgt_pts),
                      "weight_sum_avg": wr["weight_sum_avg"],
                      "used_groups": len(wr["used_groups"])}, ensure_ascii=False))

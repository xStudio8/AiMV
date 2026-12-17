# -*- coding: utf-8 -*-
"""STATUS: SUPERSEDED（失败路线补救，已被 transfer_mmd_weights.py 的 MMD 源权重转移取代）。

ARP 权重后处理：MMD 亚毫米重合接缝顶点权重统一 + 全局归一化。

WuWa 是 MMD 网格，同一空间位置存在大量重合/接缝顶点（l0 < 0.2mm）。
ARP 自动蒙皮逐个顶点独立求解，导致同源点权重差异极大甚至权重和只有 0.69，
摆骨后这些点被不同骨拉向不同方向，视觉上就是手臂/裙摆/头饰撕成尖刺。

处理：
  1. 读全部顶点权重，去掉 <1e-4 的噪声组
  2. 每个顶点权重和归一化到 1
  3. KD-tree (r=0.5mm) + 并查集找重合簇，簇内所有顶点统一为簇平均权重
  4. 按 (组名, 量化权重) 批量写回，避免逐顶点 18 万次 add
  5. 另存新 .blend（不覆盖 ARP 原始产物），写诊断 JSON

  blender.exe -b --python Scripts/MV/tools/fix_wuwa_weights.py -- <in.blend>
"""
import bpy
import os
import sys
import json
from collections import defaultdict
from mathutils.kdtree import KDTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wuwapipe as wp  # noqa: E402

wp.route_guard(wp.ROUTE_SUPERSEDED,
               "ARP 自动蒙皮权重补救已由 transfer_mmd_weights.py 取代")

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))  # <工程根>
OUT_DIR = ROOT + "/Assets/mv/role/WuWa/arp"
_argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
SRC = _argv[0] if _argv else OUT_DIR + "/WuWa_arp_full.blend"
STEM = os.path.splitext(os.path.basename(SRC))[0]
OUT = OUT_DIR + "/" + STEM + "_wfix_v2.blend"
REPORT = OUT_DIR + "/" + STEM + "_wfix_v2.json"
MESH_NAME = "R2T1QianXiaMd20011_LOD0"
# v1 用 0.5mm 漏掉了 0.53~0.68mm 的 MMD 接缝对；实测最坏边 l0 集中在 5~7e-4
CLUSTER_R = 0.0012
MIN_W = 1e-4
FINGER_TOKENS = ("pinky", "ring", "middle", "index", "thumb")


def fold_name(nm):
    """手指细骨权重并入 hand；ARP 的 stretch/twist 才是真正的四肢变形骨，必须保留。"""
    if any(t in nm for t in FINGER_TOKENS):
        return "hand.l" if nm.endswith(".l") else ("hand.r" if nm.endswith(".r") else nm)
    return nm

rep = {"src": SRC, "out": OUT, "cluster_r": CLUSTER_R, "ok": False}


def finish(code, reason=""):
    rep["ok"] = code == 0
    if reason:
        rep["fail"] = reason
    with open(REPORT, "w", encoding="utf-8") as f:
        json.dump(rep, f, ensure_ascii=False, indent=2, default=str)
    print("[WEIGHTFIX] %s %s" % ("PASS" if code == 0 else "FAIL", reason))
    sys.stdout.flush()
    os._exit(code)


def hook(t, v, tb):
    sys.__excepthook__(t, v, tb)
    finish(1, "exception: %r" % (v,))


sys.excepthook = hook
bpy.ops.wm.open_mainfile(filepath=SRC)
mesh = bpy.data.objects.get(MESH_NAME)
if mesh is None:
    finish(1, "mesh not found")
gidx_name = {g.index: g.name for g in mesh.vertex_groups}
name_gidx = {v: k for k, v in gidx_name.items()}
rep["vgroups"] = len(gidx_name)
rep["shape_keys"] = len(mesh.data.shape_keys.key_blocks) if mesh.data.shape_keys else 0
if rep["shape_keys"]:
    finish(1, "unexpected shape keys, bmesh-free path assumed; refuse to strip")

verts = mesh.data.vertices
n = len(verts)
rest = [v.co.copy() for v in verts]
weights = []
sum_before = 0.0
zero_before = 0
folded_names = set()
for v in verts:
    w = {}
    s = 0.0
    for g in v.groups:
        nm = gidx_name.get(g.group)
        if nm and g.weight >= MIN_W:
            tgt = fold_name(nm)
            if tgt != nm:
                folded_names.add(nm)
                nm = tgt
            w[nm] = w.get(nm, 0.0) + g.weight
            s += g.weight
    if not w:
        zero_before += 1
        w = {"root.x": 1.0}
        s = 1.0
    w = {k: val / s for k, val in w.items()}
    sum_before += s
    weights.append(w)
rep["folded_groups"] = sorted(folded_names)
rep["folded_groups_n"] = len(folded_names)
rep["weight_sum_before_avg"] = round(sum_before / n, 5)
rep["zero_weight_vertices_before"] = zero_before

# 重合簇：并查集
parent = list(range(n))
rank = [0] * n


def find(x):
    while parent[x] != x:
        parent[x] = parent[parent[x]]
        x = parent[x]
    return x


def union(a, b):
    ra, rb = find(a), find(b)
    if ra == rb:
        return
    if rank[ra] < rank[rb]:
        ra, rb = rb, ra
    parent[rb] = ra
    if rank[ra] == rank[rb]:
        rank[ra] += 1


kd = KDTree(n)
for i, co in enumerate(rest):
    kd.insert(co, i)
kd.balance()
pair_count = 0
for i in range(n):
    for _co, j, _d in kd.find_range(rest[i], CLUSTER_R):
        if j > i:
            union(i, j)
            pair_count += 1

clusters = defaultdict(list)
for i in range(n):
    clusters[find(i)].append(i)
multi = {k: v for k, v in clusters.items() if len(v) > 1}
rep["clusters_total"] = len(clusters)
rep["clusters_multi"] = len(multi)
rep["pairs_merged"] = pair_count
rep["verts_in_multi"] = sum(len(v) for v in multi.values())
rep["max_cluster_size"] = max((len(v) for v in multi.values()), default=1)

# 簇内统一为平均权重
changed = 0
for members in multi.values():
    acc = defaultdict(float)
    for i in members:
        for nm, val in weights[i].items():
            acc[nm] += val
    avg = {nm: val / len(members) for nm, val in acc.items()}
    s = sum(avg.values())
    avg = {nm: val / s for nm, val in avg.items()}
    for i in members:
        if weights[i] != avg:
            weights[i] = avg
            changed += 1
rep["verts_rewritten"] = changed

# 批量写回：量化到 1e-3，按组聚合索引
mesh.vertex_groups.clear()
new_groups = {nm: mesh.vertex_groups.new(name=nm) for nm in name_gidx}
buckets = defaultdict(lambda: defaultdict(list))
for i, w in enumerate(weights):
    for nm, val in w.items():
        q = round(val, 3)
        if q >= MIN_W:
            buckets[nm][q].append(i)
add_calls = 0
for nm, qd in buckets.items():
    g = new_groups[nm]
    for q, idxs in qd.items():
        g.add(idxs, q, "REPLACE")
        add_calls += 1
rep["add_calls"] = add_calls

# 复核写回结果
sum_after = 0.0
zero_after = 0
step = max(1, n // 4000)
sample_n = 0
for i in range(0, n, step):
    gs = verts[i].groups
    s = sum(g.weight for g in gs)
    sum_after += s
    sample_n += 1
    if len(gs) == 0:
        zero_after += 1
rep["weight_sum_after_avg"] = round(sum_after / sample_n, 5)
rep["zero_weight_vertices_after"] = zero_after
if zero_after:
    finish(1, "zero-weight vertices remain after writeback")

bpy.ops.wm.save_as_mainfile(filepath=OUT)
rep["saved_size"] = os.path.getsize(OUT)
finish(0, "")

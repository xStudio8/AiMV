# -*- coding: utf-8 -*-
"""WuWa / ARP 无头管线共享层：单一事实源 + 报告门禁 + 公共实现。

放在 _debug/ 而不是 blender/rig/：doctor 的 check_rig_module 只扫 blender/rig/，
向那里加模块会改变 77/0/0/6 基线；这批脚本是 PoC 链，共享层随它们留在豁免区。

报告层直接复用工程单一事实源 Scripts/MV/mv_report.py（13 字段 envelope、
原子写、payload_sha256、逐项重算、新鲜度），不自建第二套结论字段。

  ACTIVE 链路: export_wuwa_mesh_fbx -> bind_wuwa_arp_full
              -> transfer_mmd_weights -> verify_wuwa_arp_bind
              -> retarget_paragon_to_arp
"""
from __future__ import annotations

import os
import sys
import json
import time
from collections import defaultdict

_HERE = os.path.dirname(os.path.abspath(__file__))
SETUP = os.path.dirname(os.path.dirname(_HERE))   # Scripts/MV
ROOT = os.path.dirname(os.path.dirname(SETUP))    # 工程根
WUWA = os.path.join(ROOT, "MV", "pro", "lib", "char", "WuWa")
OUT_DIR = os.path.join(WUWA, "arp")

# ---- 产物链（唯一事实源）----
PILOT = os.path.join(WUWA, "WuWa_MV_meta_pilot.blend")
MESH_FBX = os.path.join(OUT_DIR, "WuWa_mesh.fbx")
BIND_BLEND = os.path.join(OUT_DIR, "WuWa_arp_full.blend")
BIND_FBX = os.path.join(OUT_DIR, "WuWa_arp_full.fbx")
TRANSFER_BLEND = os.path.join(OUT_DIR, "WuWa_arp_mmdsrc_fold.blend")
DANCE_BLEND = os.path.join(WUWA, "WuWa_MV_dance.blend")
PARAGON_FBX = os.path.join(
    os.path.dirname(ROOT), "Assets", "animation", "ParagonAnimationsRetargetedToManny",
    "CountessManny", "Emotes", "Emote_70sDance_Loop.FBX")

REPORT_MESH = os.path.join(OUT_DIR, "wuwa_mesh_export.json")
REPORT_BIND = os.path.join(OUT_DIR, "WuWa_arp_full_bind.json")
REPORT_TRANSFER = os.path.join(OUT_DIR, "wuwa_arp_mmdsrc_fold_transfer.json")
REPORT_DANCE = os.path.join(OUT_DIR, "wuwa_dance_verify.json")

MESH_NAME = "R2T1QianXiaMd20011_LOD0"

# ---- 门禁阈值（各脚本不得再各写一套）----
P99_LIMIT = 2.0
ABS_P99_LIMIT = 0.08       # 全量绝对边长变化 p99（m），对 MMD 短边鲁棒
MIN_SHAPE_P99 = 1.02       # 摆骨/动画必须产生真实形变，排除整体刚体运动
BBOX_MIN_RATIO = 0.4
BBOX_MAX_RATIO = 2.5
MOVE_MIN = 1e-3
MIN_W = 1e-4
EDGE_SAMPLE = 4000
MATCH_MAX_DIST = 0.01
NEGATIVE_SEED = 20261111
FRAMES = (1, 19, 37, 55, 73)
SWING = (
    ("spine_01.x", (0, 0, 1), 20), ("spine_02.x", (0, 0, 1), 15),
    ("arm.l", (1, 0, 0), 60), ("arm.r", (1, 0, 0), -60),
    ("forearm.l", (1, 0, 0), 45), ("forearm.r", (1, 0, 0), -45),
    ("thigh.l", (1, 0, 0), 30), ("leg.r", (1, 0, 0), 40),
    ("head.x", (0, 0, 1), 15),
)
CAM_FRONT = (0.0, -3.0, 0.9)
CAM_THREEQ = (2.0, -3.0, 1.35)
CAM_TARGET = (0.0, 0.0, 0.78)

ROUTE_ACTIVE = "ACTIVE"
ROUTE_FAILED = "FAILED_ROUTE"
ROUTE_PROBE = "PROBE_ONLY"
ROUTE_SUPERSEDED = "SUPERSEDED"

# ---- 路线单一索引（禁删约定下用状态标注代替删除）----
# status / stage / 输入 / 输出 / 后继脚本。只有 ACTIVE 链路允许进调度入口。
ROUTES = {
    "export_wuwa_mesh_fbx.py": (ROUTE_ACTIVE, 1, "pilot .blend", "WuWa_mesh.fbx",
                                "bind_wuwa_arp_full.py"),
    "bind_wuwa_arp_full.py": (ROUTE_ACTIVE, 2, "WuWa_mesh.fbx", "WuWa_arp_full.blend",
                              "transfer_mmd_weights.py"),
    "transfer_mmd_weights.py": (ROUTE_ACTIVE, 3, "WuWa_arp_full.blend",
                                "WuWa_arp_mmdsrc_fold.blend",
                                "verify_wuwa_arp_bind.py"),
    "verify_wuwa_arp_bind.py": (ROUTE_ACTIVE, 4, "WuWa_arp_mmdsrc_fold.blend",
                                "*_verify.json + 4 PNG", "retarget_paragon_to_arp.py"),
    "retarget_paragon_to_arp.py": (ROUTE_ACTIVE, 5, "transfer .blend + Paragon FBX",
                                   "WuWa_MV_dance.blend", None),
    "wuwa_pipeline.py": (ROUTE_ACTIVE, 0, "BLENDER_EXE", "WUWA_Pipeline_result.json",
                         "一键编排/验收"),
    # 以下均已证伪或仅作排查证据，route_guard 默认拒绝执行（--force 才放行），
    # 产物写到独立命名空间，绝不覆盖成品。
    "make_wuwa_dance.py": (ROUTE_FAILED, 0, "零重定向假设（已证伪 p99=4.28）",
                           "WuWa_MV_dance_FAILEDROUTE.blend", None),
    "fix_wuwa_weights.py": (ROUTE_SUPERSEDED, 0, "ARP 自动蒙皮补救",
                            "*_wfix_v2.blend", None),
    "probe_arp_ref_bones.py": (ROUTE_PROBE, 0, "ARP human 预设", "ref 骨名单 JSON", None),
    "probe_paragon_anim.py": (ROUTE_PROBE, 0, "Paragon FBX", "动作结构 JSON", None),
    "diag_wuwa_arp_bind.py": (ROUTE_PROBE, 0, "绑定 .blend", "诊断 JSON", None),
    "diag_arp_swing.py": (ROUTE_PROBE, 0, "绑定 .blend", "四案摆骨对比", None),
    "diag_arp_short_edges.py": (ROUTE_PROBE, 0, "绑定 .blend", "边长分桶 + PNG", None),
    "diag_arp_bone_positions.py": (ROUTE_PROBE, 0, "绑定 .blend", "骨位 JSON", None),
    "diag_arp_bone_scale.py": (ROUTE_PROBE, 0, "绑定 .blend", "scale 诊断", None),
    "diag_mmd_source_weights.py": (ROUTE_PROBE, 0, "pilot .blend", "源权重 JSON", None),
}


def ensure_syspath():
    """把 _debug/ 与 Scripts/MV/ 加入 sys.path，返回 mv_report 模块。"""
    for p in (_HERE, SETUP):
        if p not in sys.path:
            sys.path.insert(0, p)
    import mv_report  # noqa: E402
    return mv_report


def parse_argv(default=None):
    i = sys.argv.index("--") + 1 if "--" in sys.argv else len(sys.argv)
    return sys.argv[i:] or (list(default or []) if default else [])


def route_guard(status, reason=""):
    """非 ACTIVE 路线默认拒绝执行，避免误跑覆盖成品/报告。"""
    if status == ROUTE_ACTIVE:
        return
    if "--force" in sys.argv:
        print("[WUWAPIPE] WARN 强制运行非 ACTIVE 路线 %s: %s" % (status, reason))
        return
    print("[WUWAPIPE] REFUSE route_status=%s: %s（加 --force 才可执行）"
          % (status, reason))
    sys.stdout.flush()
    os._exit(2)


class Run(object):
    """一次运行的报告 / 退出码 / 上游校验上下文。

    - 异常钩子覆盖所有未显式 fail 的异常（Blender -b 默认 exit 0）
    - 报告走 mv_report envelope（原子写 + 指纹 + run_complete + verdict）
    - checks 是 {name: "PASS"|"FAIL"}，让 mv_report 能逐项重算 counts
    """

    def __init__(self, generator, report_path, status=ROUTE_ACTIVE,
                 payload=None, sources=None, strict_fresh=True):
        self.mv = ensure_syspath()
        self.generator = generator
        self.report_path = report_path
        self.started = time.time()
        self.strict_fresh = strict_fresh
        self.sources = [str(s) for s in (sources or []) if s]
        self.payload = dict(payload or {})
        self.payload["route_status"] = status
        self.payload["generator"] = generator
        self.payload["checks"] = {}
        self.payload["check_details"] = {}
        self._closed = False
        os.makedirs(os.path.dirname(os.path.abspath(report_path)), exist_ok=True)
        sys.excepthook = self._hook

    def check(self, name, ok, detail=""):
        self.payload["checks"][name] = "PASS" if ok else "FAIL"
        if detail:
            self.payload["check_details"][name] = str(detail)
        if not ok:
            self.fail("%s: %s" % (name, detail))
        return self

    def fail(self, reason):
        self.payload["checks"]["_result"] = "FAIL"
        self.payload["fail_reason"] = str(reason)
        self.finish(False, reason)

    def finish(self, ok, summary=""):
        if self._closed:
            return
        self._closed = True
        if not ok:
            self.payload["checks"]["_result"] = "FAIL"
            self.payload["fail_reason"] = str(summary or self.payload.get("fail_reason", ""))
        verdict, counts = self.mv.verdict_from_levels(
            list(self.payload["checks"].values()), strict_warn=True)
        if ok and verdict != "PASS":
            verdict, counts = "FAIL", dict(counts, FAIL=counts.get("FAIL", 0) + 1)
            ok = False
        self.payload["summary"] = str(summary)
        try:
            self.mv.write_report(
                self.report_path, self.payload, generator=self.generator,
                verdict=verdict, counts=counts,
                run_complete=bool(ok), full_coverage=bool(ok),
                sources=self.sources)
        except Exception as exc:
            print("[WUWAPIPE] ERROR 报告写入失败: %r" % (exc,))
            ok = False
        print("[%s] %s %s" % (self.generator, "PASS" if ok else "FAIL", summary))
        sys.stdout.flush()
        os._exit(0 if ok else 1)

    def _hook(self, t, v, tb):
        sys.__excepthook__(t, v, tb)
        self.finish(False, "exception: %r" % (v,))

    # ---- 上游证据 ----
    def require_upstream(self, path, what, max_age_seconds=None):
        kw = {} if max_age_seconds is None else {"max_age_seconds": max_age_seconds}
        payload, _verdict, problems = self.mv.read_report(path, **kw)
        if problems:
            self.fail("上游报告 %s 不可用: %s" % (what, "; ".join(problems[:3])))
        self.check("upstream_" + what, True, path)
        return payload

    def require_fresh(self, path, what, started=None):
        st = float(started if started is not None else self.started)
        ok = (os.path.isfile(path) and os.path.getsize(path) > 0
              and os.path.getmtime(path) >= st - 2.0)
        if not ok:
            self.fail("%s 不是本次新写产物: %s" % (what, path))
        return self.check("fresh_" + what, True, path)

    def op(self, result, what):
        if "FINISHED" not in str(result):
            self.fail("%s 算子未 FINISHED: %r" % (what, result))
        return self.check("op_" + what, True, str(result))

    def artifact(self, path, what, started=None):
        self.require_fresh(path, what, started)
        self.payload.setdefault("artifacts", {})[what] = {
            "path": path, "size": os.path.getsize(path),
            "sha256": sha256_file(path)}
        return self

    def negative_control(self, injected_ok, name="negative_control"):
        """常驻负例自证：注入的伪造数据必须被同一判据拒绝。"""
        if injected_ok:
            self.fail("%s: 伪造数据竟然通过，门禁已失效" % name)
        return self.check(name, True, "injected sample rejected")


def sha256_file(path):
    import hashlib
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def bbox_points(pos, ndigits=6):
    """pos 已是同一坐标系下的点；统一 min/max/dim 与取整位数。"""
    lo = [min(p[i] for p in pos) for i in range(3)]
    hi = [max(p[i] for p in pos) for i in range(3)]
    return {"min": [round(x, ndigits) for x in lo],
            "max": [round(x, ndigits) for x in hi],
            "dim": [round(hi[i] - lo[i], ndigits) for i in range(3)]}


def world_bbox(matrix_world, pos, ndigits=6):
    return bbox_points([matrix_world @ p for p in pos], ndigits)


def bbox_ratio_ok(bb, base):
    return all(BBOX_MIN_RATIO < bb["dim"][i] / base["dim"][i] < BBOX_MAX_RATIO
               for i in range(3))


def edge_stats(rest, edges, pos, full=False, sample_n=EDGE_SAMPLE):
    """一次遍历、各排序一次：ratio 与绝对边长变化都给分位数。

    ratio 的 max 受 MMD 亚毫米短边干扰，只报告不判；abs_p99 对短边鲁棒，
    作为 ratio p99 的补充证据。
    """
    sel = edges if full else edges[::max(1, len(edges) // sample_n)][:sample_n]
    ratios, absd = [], []
    for a, b in sel:
        l0 = (rest[a] - rest[b]).length
        if l0 < 1e-7:
            continue
        l1 = (pos[a] - pos[b]).length
        ratios.append(l1 / l0)
        absd.append(abs(l1 - l0))
    ratios.sort()
    absd.sort()
    n, m = len(ratios), len(absd)

    def pct(arr, p):
        return round(arr[min(len(arr) - 1, int(len(arr) * p))], 5) if arr else None

    return {"n": n, "med": pct(ratios, 0.5), "p99": pct(ratios, 0.99),
            "max": pct(ratios, 1.0),
            "abs_p99": pct(absd, 0.99), "abs_max": pct(absd, 1.0)}


def render_camera(scene, name="WuWaCheckCam"):
    import bpy
    from mathutils import Vector
    sc = scene
    sc.render.engine = "BLENDER_WORKBENCH"
    sc.render.resolution_x = 700
    sc.render.resolution_y = 900
    sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = "PNG"
    sc.render.film_transparent = False
    sc.display.shading.light = "STUDIO"
    sc.display.shading.color_type = "MATERIAL"
    sc.display.shading.show_shadows = True
    cd = bpy.data.cameras.new(name)
    cam = bpy.data.objects.new(name, cd)
    sc.collection.objects.link(cam)
    sc.camera = cam
    cd.type = "ORTHO"
    cd.ortho_scale = 2.05
    return cam, Vector


def render_view(run, scene, cam, path, loc, target=CAM_TARGET):
    import bpy
    from mathutils import Vector
    cam.location = loc
    cam.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = path
    run.op(bpy.ops.render.render(write_still=True), "render_" + os.path.basename(path))
    run.require_fresh(path, "image_" + os.path.basename(path))
    return path


def kd_match(src_pts, tgt_pts, max_dist=MATCH_MAX_DIST):
    """世界坐标最近邻匹配源权重顶点，返回 (match_idx, stats)。"""
    from mathutils.kdtree import KDTree
    kd = KDTree(len(src_pts))
    for i, p in enumerate(src_pts):
        kd.insert(p, i)
    kd.balance()
    idx, mx, total, over = [], 0.0, 0.0, 0
    for p in tgt_pts:
        _co, i, d = kd.find(p)
        idx.append(i)
        mx = max(mx, d)
        total += d
        if d > 0.001:
            over += 1
    stats = {"verts": len(idx), "max_dist": round(mx, 7),
             "mean_dist": round(total / max(len(idx), 1), 7),
             "over_1mm": over}
    if mx > max_dist:
        raise ValueError("最近邻匹配距离 %.5fm 超过 %.5fm" % (mx, max_dist))
    return idx, stats


def write_weight_groups(mesh, weights, group_names, min_w=MIN_W):
    """按 (组名, 量化权重) 批量写回，并**全量**（非抽样）复核权重和/零权重。

    Blender 顶点组按名字匹配，clear 后重建不影响 Armature 修改器。
    """
    mesh.vertex_groups.clear()
    groups = {nm: mesh.vertex_groups.new(name=nm) for nm in group_names}
    buckets = defaultdict(lambda: defaultdict(list))
    for i, w in enumerate(weights):
        for nm, val in w.items():
            q = round(val, 3)
            if q >= min_w:
                buckets[nm][q].append(i)
    calls = 0
    for nm, qd in buckets.items():
        for q, idxs in qd.items():
            groups[nm].add(idxs, q, "REPLACE")
            calls += 1
    zero, bad, ssum, n = [], [], 0.0, len(mesh.data.vertices)
    for i in range(n):
        gs = mesh.data.vertices[i].groups
        s = sum(g.weight for g in gs)
        ssum += s
        if not gs:
            zero.append(i)
        elif abs(s - 1.0) > 0.02:
            bad.append((i, round(s, 4)))
    return {"add_calls": calls, "verts": n,
            "weight_sum_avg": round(ssum / max(n, 1), 6),
            "zero_weight": len(zero), "bad_weight_sum": len(bad),
            "bad_weight_sum_sample": bad[:10],
            "used_groups": {nm: len(qd) for nm, qd in buckets.items()}}


def require_mesh_and_rig(mesh_name=MESH_NAME):
    import bpy
    mesh = bpy.data.objects.get(mesh_name)
    arms = [o for o in bpy.context.scene.objects if o.type == "ARMATURE"]
    if mesh is None or mesh.type != "MESH":
        raise RuntimeError("网格缺失: %s" % mesh_name)
    if not arms:
        raise RuntimeError("场景中无骨架对象")
    return mesh, arms[0]

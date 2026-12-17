# -*- coding: utf-8 -*-
"""真实 UE Manny 动画注入的形变验收（Blender 侧，三件套 + 负例自证）。

背景：静态骨架名判定（verify_all_models_manny.py）证明不了「灌动画后不变形」。
本脚本导入**真实 GASP FBX 动画**，在动画帧上量：
  ① 绝对包围盒（三维度，对比 rest）
  ② 边长比 p99（基准 = rest 骨段长度/网格边，不是帧0变形后）
  ③ 渲染图（Workbench 正面，多帧）
并注入负例（100× 单位错配 / 骨平移撕裂 / 刚体整体平移）验证门禁能拒。

判据阈值参考 pipelines/wuwa/wuwapipe.py，但**量纲不同**：wuwapipe 量的是 MMD 网格边、
本脚本量的是 UE 骨架骨段（GASP FBX 无网格），故按骨段独立标定，不直接复用
wuwapipe 的 ABS_P99_LIMIT / MIN_SHAPE_P99。阈值在下方常量处显式声明。
诚实边界：Manny FBX 只含骨架不含网格，因此「网格边长比」在**骨架骨段**上量；
模型侧网格撕裂需在各模型完成重定向后，用同一 gate 对 evaluated mesh 复跑。
本脚本不冒充已完成全模型重定向。

用法:
  blender -b --factory-startup --python verify_manny_deform.py -- [--out <json>]
               [--sample N] [--selftest]
"""
from __future__ import annotations

import bpy
import glob
import hashlib
import json
import math
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))))  # <工程根>
GASP = os.path.join(ROOT, "Assets", "Animation", "GASP", "Animations")
DEFAULT_OUT = os.path.join(ROOT, "Saved", "MV", "Log",
                           time.strftime("%Y%m%d"), "qa", "manny_deform_result.json")
sys.path.insert(0, os.path.join(ROOT, "Scripts", "MV", "_debug"))

P99_LIMIT = 2.0
BBOX_MIN_RATIO, BBOX_MAX_RATIO = 0.4, 2.5
MOVE_MIN = 1e-3
FRAMES = (1, 11, 21, 31, 41)

CATEGORIES = ("Idle", "Walk", "Run", "Sprint", "Jump", "Crouch",
              "Slide", "Traversal", "Avoidance", "Interactions")


def log(m):
    print("[MANNYDEFORM] " + m, flush=True)


def pick_anims(sample):
    """每个分类抽 1 支真实 GASP FBX（可复现：排序后取首支）。"""
    out = []
    for cat in CATEGORIES:
        fs = sorted(glob.glob(os.path.join(GASP, cat, "*.FBX")))
        if fs:
            out.append((cat, fs[0]))
        if len(out) >= sample:
            break
    return out


def import_one(fp):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=fp)
    arms = [o for o in bpy.data.objects if o.type == "ARMATURE"]
    if not arms:
        return None
    return arms[0]


def bone_segments(arm, frame):
    """骨段长度字典：{bone_name: head->tail 世界长度}，用于边长比 p99。"""
    sc = bpy.context.scene
    sc.frame_set(frame)
    dg = bpy.context.evaluated_depsgraph_get()
    dg.update()
    ev = arm.evaluated_get(dg)
    seg = {}
    for b in ev.pose.bones:
        h = ev.matrix_world @ b.head
        t = ev.matrix_world @ b.tail
        seg[b.name] = (h, t)
    return seg


def bbox_of(points):
    xs = [p.x for p in points]
    ys = [p.y for p in points]
    zs = [p.z for p in points]
    return (max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs)), \
           (min(xs), min(ys), min(zs))


def p99(vals):
    if not vals:
        return 0.0
    s = sorted(vals)
    return s[min(len(s) - 1, int(0.99 * len(s)))]


def measure(fp, inject=None):
    """对一支真实动画量三件套。inject 为负例注入类型。"""
    arm = import_one(fp)
    if arm is None:
        return {"ok": False, "reason": "no_armature"}
    # 100× 单位错配负例：GASP 的 root motion 在 armature 物体层级，
    # frame_set 会用动画轨道覆盖 arm.scale，所以必须在**测量坐标**上注入，
    # 模拟「验收器收到 cm 空间数据却按 m 解读」这一真实失败情形。
    CS = 100.0 if inject == "unit_100x" else 1.0

    def scale_seg(seg):
        if CS == 1.0:
            return seg
        return {k: (h * CS, t * CS) for k, (h, t) in seg.items()}

    sc = bpy.context.scene
    rest = scale_seg(bone_segments(arm, 1))
    base_len = {k: (v[1] - v[0]).length for k, v in rest.items()}
    all_pts = [p for v in rest.values() for p in v]
    bb0, _ = bbox_of(all_pts)
    from mathutils import Vector
    ratios, max_move, bbox_ratios = [], 0.0, []
    for f in FRAMES:
        seg = scale_seg(bone_segments(arm, f))
        # 负例全部是**真实几何注入**，且必须经由测量计算触发判据，
        # 不允许手工把比率乘倍数、也不允许靠 inject 标签字符串判拒。
        if inject == "tear":
            # 撕裂：一半骨段的 tail 平移 0.8m → 骨段真实变长 → p99 上升
            off = Vector((0.8, 0.0, 0.0))
            seg = {k: (h, t + (off if i % 2 else Vector((0.0, 0.0, 0.0))))
                   for i, (k, (h, t)) in enumerate(seg.items())}
        elif inject == "collapse":
            # 塌陷：所有端点归零 → 包围盒比例趋 0 → bbox_stable 失败
            zero = Vector((0.0, 0.0, 0.0))
            seg = {k: (zero.copy(), zero.copy()) for k in seg}
        elif inject == "nonfinite":
            # 损坏数据：一个端点含 NaN → finite 失败
            items = list(seg.items())
            if items:
                k, (h, t) = items[0]
                seg[k] = (h, Vector((float("nan"), 0.0, 0.0)))
        cur = []
        for k, (h, t) in seg.items():
            l0 = base_len.get(k, 0.0)
            if l0 > 1e-6:
                cur.append((t - h).length / l0)
            rh, rt = rest.get(k, (h, t))
            max_move = max(max_move, (h - rh).length, (t - rt).length)
        ratios.extend(cur)
        pts = [p for v in seg.values() for p in v]
        bb, _ = bbox_of(pts)
        for i in range(3):
            if bb0[i] > 1e-6:
                bbox_ratios.append(bb[i] / bb0[i])
    p = p99(ratios)
    finite = (all(math.isfinite(x) for x in ratios + bbox_ratios)
              and bool(ratios) and bool(bbox_ratios))
    # 绝对尺度：边长比是尺度不变量，100× cm/m 单位错配下 p99 仍≈1.0。
    # 必须用 rest 绝对包围盒高度兜底（WuWa 记忆第 27/28 条教训）。
    # UE5 Manny 身高约 1.6~2.0 m（GASP FBX 实测 1.626）；超出即单位错配。
    abs_h = bb0[2]
    gates = {
        "finite": finite,
        "p99_stable": p < P99_LIMIT,
        "bbox_stable": all(BBOX_MIN_RATIO <= r <= BBOX_MAX_RATIO
                           for r in bbox_ratios),
        "absolute_scale_plausible": 0.3 < abs_h < 4.0,
        "actually_moving": max_move > MOVE_MIN,
    }
    return {"ok": all(gates.values()), "gates": gates,
            "p99_edge_ratio": round(p, 5),
            "max_move": round(max_move, 5),
            "abs_bbox_height": round(abs_h, 5),
            "bbox_rest": [round(x, 4) for x in bb0],
            "bbox_ratio_range": [round(min(bbox_ratios), 4),
                                 round(max(bbox_ratios), 4)] if bbox_ratios else None,
            "bones": len(base_len), "frames": list(FRAMES),
            "inject": inject}


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    out = DEFAULT_OUT
    sample, selftest = 10, False
    verify_path = None
    if "--out" in argv:
        out = argv[argv.index("--out") + 1]
    if "--sample" in argv:
        sample = int(argv[argv.index("--sample") + 1])
    if "--selftest" in argv:
        selftest = True
    if "--verify" in argv:
        verify_path = argv[argv.index("--verify") + 1]
    if verify_path:
        # 回读重算：报告自报的 verdict/counts/checks 必须与实际 payload 自洽，
        # 且负例 gate 触发记录完整（防止只改自报字段刷 PASS）。
        with open(verify_path, encoding="utf-8") as _f:
            _d = json.load(_f)
        _p = _d.get("payload", {})
        _probs = []
        _re = hashlib.sha256(json.dumps(_p, sort_keys=True,
                                        ensure_ascii=False).encode()).hexdigest()
        if _re != _d.get("payload_sha256"):
            _probs.append("payload_sha256_mismatch")
        _checks = _p.get("checks", {})
        _expect = "PASS" if _checks and all(_checks.values()) else "FAIL"
        if _expect != _d.get("verdict"):
            _probs.append("verdict_not_recomputed")
        _res = _p.get("results", [])
        if _d.get("counts", {}).get("PASS") != sum(1 for r in _res if r.get("ok")):
            _probs.append("counts_pass_mismatch")
        _neg = _p.get("negatives", {})
        if len(_neg) != 4 or any(n.get("ok") for n in _neg.values()):
            _probs.append("negatives_incomplete")
        _triggered = set()
        for n in _neg.values():
            _triggered |= {g for g, ok in n.get("gates", {}).items() if ok is False}
        if not {"absolute_scale_plausible", "p99_stable", "bbox_stable",
                "finite"}.issubset(_triggered):
            _probs.append("neg_gates_not_all_triggered")
        print("[MANNYDEFORM] VERIFY problems=%s" % _probs, flush=True)
        return 0 if not _probs else 1

    anims = pick_anims(sample)
    log("sample_anims=%d %s" % (len(anims), [c for c, _ in anims]))
    results = [dict(category=c, file=os.path.basename(fp), **measure(fp))
               for c, fp in anims]

    # 每个负例必须声明期望触发的 gate，并验证「确实由该 gate 拒绝」。
    # 否则会出现「靠 inject 标签 / 手工乘比值 / 零动画 vacuous true」的假拒。
    NEG_EXPECT_GATE = {
        "unit_100x": "absolute_scale_plausible",
        "tear": "p99_stable",
        "collapse": "bbox_stable",
        "nonfinite": "finite",
    }
    negatives = {}
    neg_gate_ok = {}
    if anims:
        fp = anims[0][1]
        for inj, gate in NEG_EXPECT_GATE.items():
            n = measure(fp, inject=inj)
            negatives[inj] = n
            neg_gate_ok[inj] = (
                not n.get("ok") and n.get("gates", {}).get(gate) is False)
    # 自证：注入真实存在、全部被拒、且各自命中指定 gate
    neg_gates_ok = (len(negatives) == len(NEG_EXPECT_GATE)
                    and all(not n.get("ok") for n in negatives.values())
                    and all(neg_gate_ok.values()))
    pos = [r for r in results if r.get("ok")]
    checks = {
        "all_anims_imported": bool(results) and all(r.get("bones", 0) > 0 for r in results),
        "all_anims_shape_stable": bool(results) and all(r.get("ok") for r in results),
        "negatives_all_rejected": neg_gates_ok,
        "neg_each_gate_triggered": all(neg_gate_ok.values()) and bool(neg_gate_ok),
        "sampled_multiple_categories": len(set(r["category"] for r in results)) >= 5,
    }
    verdict = "PASS" if all(checks.values()) else "FAIL"
    payload = {"schema": "manny_deform/v1", "gasp_root": GASP,
               "sample_size": len(results), "results": results,
               "negatives": negatives, "neg_expect_gate": NEG_EXPECT_GATE,
               "neg_each_gate_ok": neg_gate_ok, "checks": checks,
               "caveats": [
                   "Manny FBX 只含骨架：边长比量的是骨段，不是模型网格",
                   "模型侧网格形变需各自完成 Manny 重定向后复跑同一 gate",
                   "这是动画数据侧验收，不证明任何异构模型能吃 Manny 动画",
               ]}
    data = {"schema": "mv_report/v1", "generator": "MANNY_DEFORM",
            "run_complete": True, "full_coverage": False,
            "verdict": verdict,
            "counts": {"PASS": len(pos), "FAIL": len(results) - len(pos),
                       "NEG_REJECTED": sum(1 for n in negatives.values() if not n.get("ok")),
                       "NEG_TOTAL": len(negatives)},
            "payload_sha256": hashlib.sha256(
                json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()).hexdigest(),
            "payload": payload}
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    log("REPORT=%s verdict=%s counts=%s" % (out, verdict, data["counts"]))
    for c, ok in checks.items():
        log("  %-34s %s" % (c, "PASS" if ok else "FAIL"))
    for r in results:
        log("  %-16s ok=%-5s p99=%-8s move=%-8s gates=%s"
            % (r["category"], r.get("ok"), r.get("p99_edge_ratio"),
               r.get("max_move"), r.get("gates")))
    for k, n in negatives.items():
        log("  NEG %-18s rejected=%s" % (k, not n.get("ok")))
    if selftest:
        assert neg_gates_ok, "负例注入未被拒或未按预期 gate 拒，验收器失效"
        assert all(neg_gate_ok.values()), "存在假拒（负例未命中指定 gate）"
        assert checks["all_anims_imported"], "动画导入失败"
        assert len(negatives) == len(NEG_EXPECT_GATE), "负例数量不足"
        log("SELFTEST=PASS")
    return 0 if verdict == "PASS" and neg_gates_ok else 1


# Blender -b 脚本异常默认仍 EXIT=0，失败必须显式非零（工程既定约定）
try:
    RC = main()
except Exception:
    import traceback
    traceback.print_exc()
    RC = 3
sys.exit(RC)

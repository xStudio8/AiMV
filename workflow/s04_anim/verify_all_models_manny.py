# -*- coding: utf-8 -*-
"""所有模型 × UE Manny 动画 兼容性验收（系统 Python，纯 stdlib + rig 纯数据层）。

定位：这是**可证伪的静态门禁**，不是形变验收，也不冒充「所有模型都能播 Manny 动画」。
它回答：每个模型骨架是否具备吃 UE5 Manny 动画的**前置条件**——
  (1) 骨架存在且可判定本体（排除混入的 SourMiku 源骨架）
  (2) 与 Manny 161 骨核心链的名字映射覆盖率 / 四肢链数
  (3) 尺度与 fps 是否与 UE（m / 30fps）一致
  (4) 是否已被注册到 UE 侧 IKRig/RTG 重定向链（默认：无证据即 FAIL）

判据（无法确认一律 FAIL，不假 PASS）：
  native       + scale/fps OK + UE 重定向证据  -> PASS
  retargetable + scale/fps OK + UE 重定向证据  -> PASS(需重导时标 STALE)
  其余                                          -> FAIL / UNKNOWN

真实动画注入的形变验收（绝对包围盒 + 边长比 p99 + 渲染图）由 Blender 侧
`workflow/s04_anim/verify_manny_deform.py` 完成；UE 侧资产重导需在本机内存 >=16GB 时
按 MANUAL_RERUN.md 执行，本脚本不假装已完成。

用法:
  python Scripts/MV/workflow/s04_anim/verify_all_models_manny.py --out <report.json>
  python Scripts/MV/workflow/s04_anim/verify_all_models_manny.py --verify <report.json>
  python Scripts/MV/workflow/s04_anim/verify_all_models_manny.py --selftest
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import time
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(_HERE))))
# rig 包唯一事实源在 Blender 侧 MV/workflow/02_Rig/rig
sys.path.insert(0, os.path.join(_ROOT, "MV", "workflow", "02_Rig"))
from rig import manny_coverage as mc  # noqa: E402

RAW = os.path.join(_ROOT, "Saved", "MV", "Log", time.strftime("%Y%m%d"), "qa", "model_registry_raw.json")
DEFAULT_OUT = os.path.join(_ROOT, "Saved", "MV", "Log", time.strftime("%Y%m%d"), "qa", "all_models_manny_result.json")

# 单一事实源：会被主链消费/验收的角色模型（白名单，按角色而非文件变体）。
# 每项 = (注册表 key, 相对 <工程根>/MV/pro/lib/char 的 .blend, 说明)
MODEL_REGISTRY = {
    "id": "virtualstudio.model_registry/v1",
    "role_root": "MV/pro/lib/char",
    "source_rig_names": ["SourMiku_Rigging"],
    "manny_anim_root": "../Assets/animation/GASP/Animations",
    "manny_core_bones": list(mc.MANNY_CORE),
    "models": [
        {"key": "Nikki", "blend": "Nikki/Nikki_MV.blend", "system": "ARP"},
        {"key": "WuWa", "blend": "WuWa/WuWa_MV_dance.blend", "system": "ARP"},
        {"key": "HG_Abby", "blend": "HumGen/HG_Abby_MV_retarget_final.blend", "system": "Rigify"},
        {"key": "SwordMaiden", "blend": "SwordMaiden/SwordMaiden_MV_retarget_final.blend", "system": "Mixamo"},
        {"key": "Naraka", "blend": "Naraka/Naraka_MV_retarget_final.blend", "system": "gMan"},
        {"key": "Aerith", "blend": "FinalFantasy/Aerith.blend", "system": "Genesis8"},
        {"key": "Tully", "blend": "Tully/Tully.blend", "system": "unknown"},
        {"key": "珊迪旗袍", "blend": "珊迪旗袍.blend", "system": "unknown"},
        {"key": "moshi", "blend": "末世少女/moshi_003.blend", "system": "Genesis8"},
        {"key": "Zero", "blend": "Zero/Zero.blend", "system": "unknown"},
        {"key": "SourMiku_src", "blend": "SourMiku/SourMiku.blend", "system": "MMD", "is_source": True},
    ],
}

# UE 侧重定向证据：以落盘报告为唯一外部真值；缺证据即 FAIL，不猜。
UE_EVIDENCE_ROOTS = [
    "Content/Characters/Motions/Retargeted_GASP",
    "Content/Characters/Motions/Retargeted_GASP_To_FBX",
    "Content/Characters/Motions/Retargeted_GASP_To_Fritia",
]
# 「全量重定向完成」必须由本次可复跑的 envelope 报告证明，不能硬编码：
# 报告须逐项重算通过、新鲜、full_coverage=True、覆盖 1879 支、且逐模型有产物。
FULL_RETARGET_REPORT = os.environ.get(
    "MV_FULL_RETARGET_REPORT",
    os.path.join(_ROOT, "Saved", "MV", "Log", time.strftime("%Y%m%d"), "qa", "full_manny_retarget_result.json"))
GASP_TOTAL = 1879
MIN_UASSET_PER_MODEL = GASP_TOTAL


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


def _norm_rel(p):
    return p.replace("\\", "/").replace(".blend", "")


def load_raw():
    with open(RAW, encoding="utf-8") as f:
        return json.load(f)


def ue_evidence():
    """只读统计 UE 侧已落盘的重定向产物（不进引擎、不解析 uasset 内容）。"""
    out = {}
    for rel in UE_EVIDENCE_ROOTS:
        p = os.path.join(_ROOT, rel.replace("/", os.sep))
        n = 0
        if os.path.isdir(p):
            for _, _, fs in os.walk(p):
                n += sum(1 for x in fs if x.lower().endswith(".uasset"))
        out[rel] = {"path": rel, "exists": os.path.isdir(p), "uasset_count": n}
    return out


def full_retarget_evidence(ue):
    """从可复跑 envelope 报告判定「全量重定向 + 资产重导」是否真的完成。

    判据（全部满足才算 True，任一无法确认即 False）：
      - 报告存在且经 mv_report.verify_report 逐项重算无 problems（指纹/新鲜度/字段）
      - verdict=PASS / run_complete / full_coverage
      - payload 声明覆盖 1879 支、逐个模型产物数 >= 1879
      - 磁盘产物目录 uasset 数与报告一致（防只改报告不落资产）
      - 明确声明 UE Skeleton/AnimSequence/IKRig 已按新参数重建
    """
    ev = {"report": FULL_RETARGET_REPORT, "ok": False, "problems": []}
    if not os.path.isfile(FULL_RETARGET_REPORT):
        ev["problems"].append("report_missing")
        return ev
    try:
        import mv_report
        probs = mv_report.verify_report(FULL_RETARGET_REPORT, require_checks=True)
    except Exception as e:
        ev["problems"].append("verify_exception:%r" % e)
        return ev
    if probs:
        ev["problems"].extend(probs[:8])
        return ev
    with open(FULL_RETARGET_REPORT, encoding="utf-8") as f:
        d = json.load(f)
    p = d.get("payload", {})
    ev["problems"] += [x for x, ok in (
        ("verdict_not_pass", d.get("verdict") == "PASS"),
        ("not_run_complete", d.get("run_complete") is True),
        ("not_full_coverage", d.get("full_coverage") is True),
        ("total_not_1879", p.get("total_anims") == GASP_TOTAL),
        ("assets_not_reimported", p.get("ue_assets_reimported") is True),
    ) if not ok]
    per = p.get("per_model_counts", {})
    keys = [s["key"] for s in MODEL_REGISTRY["models"] if not s.get("is_source")]
    if not per or any(int(per.get(k, 0) or 0) < MIN_UASSET_PER_MODEL for k in keys):
        ev["problems"].append("per_model_counts_incomplete")
    # 磁盘交叉核对：必须是**逐模型产物目录**各自 >=1879，不能用三个目录的总数。
    # 历史落盘 1879+1601+2 总数已达标但只有一个模型，用总数判会假 PASS。
    missing_dirs = []
    for k in keys:
        d = os.path.join(_ROOT, "Content", "Characters", "Motions",
                         "Retargeted_GASP_To_" + k)
        n = 0
        if os.path.isdir(d):
            for _, _, fs in os.walk(d):
                n += sum(1 for x in fs if x.lower().endswith(".uasset"))
        if n < MIN_UASSET_PER_MODEL:
            missing_dirs.append("%s:%d" % (k, n))
        ev.setdefault("disk_per_model", {})[k] = n
    if missing_dirs:
        ev["problems"].append("disk_per_model_incomplete:" + ",".join(missing_dirs[:4]))
    disk = sum(v.get("uasset_count", 0) for v in ue.values())
    ev["ok"] = not ev["problems"]
    ev["disk_uasset_total"] = disk
    ev["per_model_counts"] = dict(per)
    return ev


def check_model(spec, raw, ue, full_ev=None):
    """单模型判定。返回带证据的 check 字典（逐字段可复算）。"""
    rel = (spec["blend"]).replace("/", os.sep)
    rec = raw["models"].get(rel)
    r = {"key": spec["key"], "blend": spec["blend"], "system_declared": spec["system"]}
    if rec is None or rec.get("error"):
        r.update({"verdict": "UNKNOWN", "reason": "raw_evidence_missing",
                  "detail": rec.get("error") if rec else "not_collected"})
        return r
    if spec.get("is_source"):
        r["verdict"] = "N/A"
        r["reason"] = "source_model_not_a_delivery_character"
        r["armatures_all"] = {a["object"]: a["bones"] for a in rec.get("armatures", [])}
        return r
    arms = rec.get("armatures", [])
    non_src = [a for a in arms if not a.get("is_source_rig")]
    primary = rec.get("primary_armature")
    r["armatures_all"] = {a["object"]: a["bones"] for a in arms}
    r["source_rig_present"] = len(non_src) != len(arms)
    r["primary_armature"] = primary
    r["primary_low_confidence"] = bool(rec.get("primary_low_confidence"))
    if not non_src or primary is None:
        r.update({"verdict": "UNKNOWN",
                  "reason": "no_character_armature",
                  "detail": "仅源骨架或无骨架"})
        return r
    if r["primary_low_confidence"]:
        r.update({"verdict": "UNKNOWN",
                  "reason": "primary_armature_ambiguous",
                  "detail": "多骨架候选骨数接近，无法自动判定角色本体"})
        return r
    pa = next((a for a in arms if a["object"] == primary), None)
    names = pa.get("bone_names", []) if pa else []
    r["bone_count"] = len(names)
    cls = mc.classify(names)
    r["manny_level"] = cls["level"]
    r["manny_coverage"] = cls["coverage"]["ratio"]
    r["manny_mapped"] = cls["coverage"]["mapped"]
    r["manny_limb_chains"] = cls["coverage"]["limb_chains_mapped"]
    r["manny_missing"] = cls["coverage"]["missing"]
    r["armature_scale"] = pa.get("scale", [1, 1, 1])
    r["fps"] = rec.get("fps")
    r["source_rig_pollution"] = r["source_rig_present"]

    # 尺度：GASP FBX 导入后 arm.scale=0.01；工程内模型应为 1.0（m）
    # 空列表 all([])=True 会跳过判据，必须显式要求 3 个分量
    sc = r["armature_scale"]
    scale_ok = bool(sc) and len(sc) >= 3 and all(
        abs(float(x) - 1.0) < 0.02 for x in sc[:3])
    fps_ok = abs(float(r["fps"] or 0) - 30.0) < 0.01
    r["scale_ok"], r["fps_ok"] = scale_ok, fps_ok

    # UE 重定向证据：动态从可复跑 envelope 计算，不硬编码（否则门禁恒 FAIL、
    # 即便将来真的重导完也失去区分能力）。
    full_ev = full_ev or {"ok": False, "problems": ["evidence_not_evaluated"]}
    r["ue_retarget_evidence"] = ue
    r["full_retarget_evidence"] = full_ev
    per = (full_ev.get("payload") or {}).get("per_model_counts", {}) \
        if isinstance(full_ev.get("payload"), dict) else full_ev.get("per_model_counts", {})
    r["ue_full_retarget_done"] = bool(
        full_ev.get("ok") and int(per.get(spec["key"], 0) or 0) >= GASP_TOTAL)
    r["ue_asset_reimport_done"] = bool(full_ev.get("ok"))

    # 无法确认一律 FAIL：UE 侧未重导 + 未建立该模型 RTG = 不能宣称可播
    reasons = []
    if cls["level"] == "incompatible":
        reasons.append("manny_incompatible")
    if not scale_ok:
        reasons.append("armature_scale_not_1")
    if not fps_ok:
        reasons.append("fps_not_30")
    if not r["ue_full_retarget_done"]:
        reasons.append("ue_full_retarget_not_done")
    if not r["ue_asset_reimport_done"]:
        reasons.append("ue_assets_stale")
    r["verdict"] = "FAIL" if reasons else "PASS"
    r["reasons"] = reasons
    return r


def build_report(out_path):
    raw = load_raw()
    ue = ue_evidence()
    full_ev = full_retarget_evidence(ue)
    models = [check_model(s, raw, ue, full_ev) for s in MODEL_REGISTRY["models"]]
    delivery = [m for m in models if m.get("verdict") != "N/A"]
    checks = [
        {"id": "all_models_collected", "ok": all(
            m.get("reason") != "raw_evidence_missing" for m in models)},
        {"id": "no_unknown", "ok": all(m.get("verdict") != "UNKNOWN" for m in delivery)},
        {"id": "manny_native_or_retargetable", "ok": all(
            m.get("manny_level") in ("native", "retargetable") for m in delivery)},
        {"id": "unit_and_fps_consistent", "ok": all(
            m.get("scale_ok") and m.get("fps_ok") for m in delivery)},
        {"id": "ue_full_retarget_evidence", "ok": all(
            m.get("ue_full_retarget_done") for m in delivery)},
        {"id": "ue_assets_reimported", "ok": all(
            m.get("ue_asset_reimport_done") for m in delivery)},
    ]
    verdict = "PASS" if all(c["ok"] for c in checks) else "FAIL"
    payload = {
        "schema": "all_models_manny/v1",
        "registry": MODEL_REGISTRY,
        "raw_snapshot_sha256": sha256_file(RAW),
        "ue_evidence": ue,
        "full_retarget_evidence": full_ev,
        "models": models,
        "checks": checks,
        "caveats": [
            "静态骨架名/单位判定，不证明形变正确；形变需绝对包围盒+p99+渲染图",
            "UE 侧 1879 支全量重定向本机内存不足(5.6GB/页面文件4GB)，历史 OOM",
            "已落盘 UE Skeleton/AnimSequence/IKRig 为旧参数产物，未重导",
        ],
    }
    data = {
        "schema": "mv_report/v1", "schema_version": 1,
        "generator": "VERIFY_ALL_MODELS_MANNY",
        "run_complete": True, "full_coverage": len(delivery) == len(MODEL_REGISTRY["models"]) - 1,
        "verdict": verdict,
        "counts": {"PASS": sum(1 for m in delivery if m["verdict"] == "PASS"),
                   "FAIL": sum(1 for m in delivery if m["verdict"] == "FAIL"),
                   "UNKNOWN": sum(1 for m in delivery if m["verdict"] == "UNKNOWN"),
                   "N/A": sum(1 for m in models if m.get("verdict") == "N/A"),
                   "CHECKS_PASS": sum(1 for c in checks if c["ok"]),
                   "CHECKS_FAIL": sum(1 for c in checks if not c["ok"])},
        "payload_sha256": hashlib.sha256(
            json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()).hexdigest(),
        "payload": payload,
    }
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    tmp = out_path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, out_path)
    return data


def verify_report(path):
    """逐项重算，重算输入一律取**独立外部真值**，不信用同一份 payload 的自报值。

    独立复核发现旧版把 ue_evidence / per_model_counts / checks 都从 payload
    副本重算，等于「自己验自己」，重签 + 全字段自洽即可刷成 PASS。这里改为：
      - ue_evidence() 重新 os.walk 磁盘
      - RAW 快照 sha256 与磁盘比对，并从 RAW 重新 classify 骨名
      - 6 个 check 逐项从 models 实际字段重算
      - 所有 counts 字段重算
    """
    with open(path, encoding="utf-8") as f:
        d = json.load(f)
    problems = []
    p = d.get("payload", {})
    if d.get("generator") != "VERIFY_ALL_MODELS_MANNY":
        problems.append("bad_generator")
    if d.get("schema") != "mv_report/v1" or not d.get("run_complete"):
        problems.append("legacy_or_incomplete_report")
    recomputed = hashlib.sha256(
        json.dumps(p, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    if recomputed != d.get("payload_sha256"):
        problems.append("payload_sha256_mismatch")

    # ---- 外部真值 1：磁盘 uasset 数（不取 payload 副本）----
    real_ue = ue_evidence()
    real_disk = sum(int(v.get("uasset_count", 0) or 0) for v in real_ue.values())
    rep_ue = p.get("ue_evidence", {})
    for k, v in real_ue.items():
        rv = rep_ue.get(k, {})
        if int(rv.get("uasset_count", -1) or -1) != int(v["uasset_count"]):
            problems.append("ue_evidence_not_recomputed:" + k)
    # ---- 外部真值 2：RAW 快照指纹 ----
    if p.get("raw_snapshot_sha256") != sha256_file(RAW):
        problems.append("raw_snapshot_stale")
    # ---- 外部真值 3：registry 全量对齐（不只 id，防把难看模型标 is_source）----
    if p.get("registry") != MODEL_REGISTRY:
        problems.append("registry_not_recomputed")

    models = p.get("models", [])
    if len(models) != len(MODEL_REGISTRY["models"]):
        problems.append("model_registry_trimmed")
    # N/A 只能给注册表里声明 is_source 的项
    src_keys = {s["key"] for s in MODEL_REGISTRY["models"] if s.get("is_source")}
    for m in models:
        if m.get("verdict") == "N/A" and m.get("key") not in src_keys:
            problems.append("na_escape:" + str(m.get("key")))

    # ---- 外部真值 4：从 RAW 重新 classify，逐模型重算 manny_level / scale / fps ----
    raw = load_raw()
    by_key = {m.get("key"): m for m in models}
    for spec in MODEL_REGISTRY["models"]:
        if spec.get("is_source"):
            continue
        m = by_key.get(spec["key"])
        if m is None:
            problems.append("model_missing:" + spec["key"])
            continue
        rec = raw["models"].get(spec["blend"].replace("/", os.sep), {})
        # UNKNOWN 提前返回的模型没有骨架重算字段，跳过（但仍须被
        # no_unknown check 覆盖，见下方 expect_checks）
        if m.get("verdict") == "UNKNOWN":
            if m.get("reason") not in ("no_character_armature",
                                       "primary_armature_ambiguous",
                                       "raw_evidence_missing"):
                problems.append("unknown_reason_invalid:" + spec["key"])
            continue
        pa = next((a for a in rec.get("armatures", [])
                   if a["object"] == rec.get("primary_armature")), None)
        if pa:
            cls = mc.classify(pa.get("bone_names", []))
            if m.get("manny_level") != cls["level"]:
                problems.append("manny_level_not_recomputed:" + spec["key"])
            if abs(float(m.get("manny_coverage", 0) or 0)
                   - cls["coverage"]["ratio"]) > 1e-4:
                problems.append("manny_coverage_not_recomputed:" + spec["key"])
            scale = pa.get("scale")
            scale_ok = bool(scale) and len(scale) >= 3 and all(
                abs(float(x) - 1.0) < 0.02 for x in scale[:3])
            if bool(m.get("scale_ok")) != scale_ok:
                problems.append("scale_ok_not_recomputed:" + spec["key"])
        fps_ok = abs(float(rec.get("fps", 0) or 0) - 30.0) < 0.01
        if bool(m.get("fps_ok")) != fps_ok:
            problems.append("fps_ok_not_recomputed:" + spec["key"])

    # ---- 外部真值 5：full_retarget 报告文件真实存在且经上游逐项重算 ----
    fe = p.get("full_retarget_evidence", {})
    fe_truth = full_retarget_evidence(real_ue)
    recomputed_ok = bool(fe_truth.get("ok"))
    if bool(fe.get("ok")) != recomputed_ok:
        problems.append("full_retarget_evidence_not_recomputed")
    for m in models:
        if m.get("verdict") == "N/A":
            continue
        expect_done = recomputed_ok and int(
            (fe_truth.get("per_model_counts") or {}).get(m.get("key"), 0) or 0) >= GASP_TOTAL
        if bool(m.get("ue_full_retarget_done")) != bool(expect_done):
            problems.append("ue_full_retarget_done_not_recomputed:" + str(m.get("key")))
        if bool(m.get("ue_asset_reimport_done")) != recomputed_ok:
            problems.append("ue_asset_reimport_done_not_recomputed:" + str(m.get("key")))
        # 逐模型 verdict/reasons 自洽：有 reasons 却标 PASS 必拒
        if m.get("verdict") == "PASS" and m.get("reasons"):
            problems.append("pass_with_reasons:" + str(m.get("key")))
        if (m.get("manny_level") == "incompatible" or
                m.get("scale_ok") is False or m.get("fps_ok") is False) and \
                m.get("verdict") == "PASS":
            problems.append("pass_with_bad_rig:" + str(m.get("key")))

    # ---- checks 逐项从 models 重算 ----
    delivery = [m for m in models if m.get("verdict") != "N/A"]
    expect_checks = {
        "all_models_collected": all(
            m.get("reason") != "raw_evidence_missing" for m in models),
        "no_unknown": all(m.get("verdict") != "UNKNOWN" for m in delivery),
        "manny_native_or_retargetable": all(
            m.get("manny_level") in ("native", "retargetable") for m in delivery),
        "unit_and_fps_consistent": all(
            m.get("scale_ok") and m.get("fps_ok") for m in delivery),
        "ue_full_retarget_evidence": all(
            m.get("ue_full_retarget_done") for m in delivery),
        "ue_assets_reimported": all(
            m.get("ue_asset_reimport_done") for m in delivery),
    }
    rep_checks = {c["id"]: c.get("ok") for c in p.get("checks", [])}
    for cid, ok in expect_checks.items():
        if rep_checks.get(cid) != ok:
            problems.append("check_not_recomputed:" + cid)
    expect_v = "PASS" if all(expect_checks.values()) else "FAIL"
    if expect_v != d.get("verdict"):
        problems.append("verdict_not_recomputed")
    # counts 全字段重算
    c = d.get("counts", {})
    expect_counts = {
        "PASS": sum(1 for m in delivery if m.get("verdict") == "PASS"),
        "FAIL": sum(1 for m in delivery if m.get("verdict") == "FAIL"),
        "UNKNOWN": sum(1 for m in delivery if m.get("verdict") == "UNKNOWN"),
        "N/A": sum(1 for m in models if m.get("verdict") == "N/A"),
        "CHECKS_PASS": sum(1 for v in expect_checks.values() if v),
        "CHECKS_FAIL": sum(1 for v in expect_checks.values() if not v),
    }
    for k, v in expect_counts.items():
        if c.get(k) != v:
            problems.append("count_not_recomputed:" + k)
    return problems


def _selftest_raw():
    """Synthetic raw snapshot so selftest runs without a prior Blender collection."""
    models = {}
    for spec in MODEL_REGISTRY["models"]:
        rel = spec["blend"].replace("/", os.sep)
        if spec.get("is_source"):
            names = ["root"]
            obj = "SourMiku_Rigging"
            is_src = True
        else:
            names = ["root"] if spec["key"] == "Tully" else list(mc.MANNY_CORE)
            obj = "Armature_" + spec["key"]
            is_src = False
        arm = {"object": obj, "bones": len(names), "bone_names": names,
               "is_source_rig": is_src, "scale": [1, 1, 1], "skinned_verts": 0}
        models[rel] = {
            "rel": rel, "exists": True, "armatures": [arm], "meshes": 0,
            "mesh_verts_total": 0, "actions": [], "fps": 30,
            "frame_range": [1, 250], "primary_armature": obj,
            "primary_low_confidence": False,
        }
    return {"schema": "model_registry_raw/v1", "root": "", "models": models}


def selftest():
    """常驻负例：伪造/裁剪/自报 PASS 必须被拒。"""
    import tempfile
    global RAW
    old_raw = RAW
    tmp_raw = None
    if not os.path.isfile(RAW):
        tmp_raw = os.path.join(tempfile.gettempdir(), "_amm_raw.json")
        with open(tmp_raw, "w", encoding="utf-8") as f:
            json.dump(_selftest_raw(), f, ensure_ascii=False)
        RAW = tmp_raw
    try:
        return _selftest_cases(tempfile)
    finally:
        RAW = old_raw


def _selftest_cases(tempfile):
    base = build_report(os.path.join(tempfile.gettempdir(), "_amm_base.json"))
    assert base["verdict"] in ("PASS", "FAIL")
    assert not verify_report(os.path.join(tempfile.gettempdir(), "_amm_base.json"))
    cases = {}
    # 1. 把 verdict 刷成 PASS（不重签/不重算 checks）
    d = dict(base); d["verdict"] = "PASS"
    cases["verdict_flip"] = d
    # 2. 把 FAIL 的 checks 全刷 True 但 verdict 不改（不一致）
    d2 = json.loads(json.dumps(base))
    for c in d2["payload"]["checks"]:
        c["ok"] = True
    cases["checks_flip_no_resign"] = d2
    # 3. 裁剪模型清单（缩小覆盖范围）
    d3 = json.loads(json.dumps(base))
    d3["payload"]["models"] = d3["payload"]["models"][:3]
    cases["models_trimmed"] = d3
    # 4. 改 registry id
    d4 = json.loads(json.dumps(base))
    d4["payload"]["registry"]["id"] = "fake/v9"
    cases["registry_id_flip"] = d4
    # 5. 自报 PASS 但保留 reasons
    d5 = json.loads(json.dumps(base))
    for m in d5["payload"]["models"]:
        if m.get("verdict") == "FAIL":
            m["verdict"] = "PASS"
    d5["payload_sha256"] = hashlib.sha256(
        json.dumps(d5["payload"], sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    cases["pass_with_reasons"] = d5
    # 6. 自报「全量重导已完成」（只改 ok，不动磁盘证据/逐模型数）必须被拒
    d6 = json.loads(json.dumps(base))
    d6["payload"]["full_retarget_evidence"]["ok"] = True
    d6["payload"]["full_retarget_evidence"]["problems"] = []
    d6["payload_sha256"] = hashlib.sha256(
        json.dumps(d6["payload"], sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    cases["full_retarget_selfreported"] = d6
    # 7. 把某个模型的 ue_full_retarget_done 刷成 True（未重算证据）
    d7 = json.loads(json.dumps(base))
    for m in d7["payload"]["models"]:
        m["ue_full_retarget_done"] = True
    d7["payload_sha256"] = hashlib.sha256(
        json.dumps(d7["payload"], sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    cases["model_done_flag_flip"] = d7
    # 8. **完全自洽伪造 PASS**：重签 + 全字段对齐（独立复核旧版的最大漏洞）。
    #    checks 全 True / 每模型 verdict=PASS + reasons 清空 / fe.ok=True +
    #    per_model_counts 全 1879 / counts 对齐 / registry 不动。
    #    旧版因所有重算输入都来自 payload 自身会接受；新版必须靠外部真值拒绝。
    d8 = json.loads(json.dumps(base))
    d8["verdict"] = "PASS"
    for c in d8["payload"]["checks"]:
        c["ok"] = True
    keys = [s["key"] for s in MODEL_REGISTRY["models"] if not s.get("is_source")]
    for m in d8["payload"]["models"]:
        if m.get("verdict") == "N/A":
            continue
        m["verdict"] = "PASS"
        m["reasons"] = []
        m["ue_full_retarget_done"] = True
        m["ue_asset_reimport_done"] = True
    fe8 = d8["payload"]["full_retarget_evidence"]
    fe8["ok"] = True
    fe8["problems"] = []
    fe8["per_model_counts"] = {k: GASP_TOTAL for k in keys}
    for v in d8["payload"]["ue_evidence"].values():
        v["uasset_count"] = GASP_TOTAL
    d8["counts"] = {"PASS": len(keys), "FAIL": 0, "UNKNOWN": 0, "N/A": 1,
                    "CHECKS_PASS": 6, "CHECKS_FAIL": 0}
    d8["payload_sha256"] = hashlib.sha256(
        json.dumps(d8["payload"], sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    cases["fully_selfconsistent_pass"] = d8
    # 9. 把「难看」模型标成 is_source 以 N/A 逃逸出 delivery
    d9 = json.loads(json.dumps(base))
    for m in d9["payload"]["models"]:
        if m.get("verdict") == "FAIL":
            m["verdict"] = "N/A"
            m["reasons"] = []
    d9["payload_sha256"] = hashlib.sha256(
        json.dumps(d9["payload"], sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    cases["na_escape"] = d9

    # 每类负例必须命中**预期的 problem 前缀**，不能只断言 problems 非空
    expect_prefix = {
        "verdict_flip": "verdict_not_recomputed",
        "checks_flip_no_resign": "payload_sha256_mismatch",
        "models_trimmed": "model_registry_trimmed",
        "registry_id_flip": "registry_not_recomputed",
        "pass_with_reasons": "pass_with_reasons",
        "full_retarget_selfreported": "full_retarget_evidence_not_recomputed",
        "model_done_flag_flip": "ue_full_retarget_done_not_recomputed",
        "fully_selfconsistent_pass": "check_not_recomputed",
        "na_escape": "na_escape",
    }
    for name, d in cases.items():
        p = os.path.join(tempfile.gettempdir(), "_amm_neg_%s.json" % name)
        with open(p, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
        probs = verify_report(p)
        assert probs, "%s 未被拒" % name
        want = expect_prefix[name]
        assert any(x.startswith(want) for x in probs), \
            "%s 命中了错误的判据: %s (期望 %s)" % (name, probs[:5], want)
    # mc 层负例
    assert mc.selftest()
    return True


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=DEFAULT_OUT)
    ap.add_argument("--verify")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        ok = selftest()
        print("[AMM] SELFTEST=%s (负例注入全部被拒)" % ok)
        return 0
    if a.verify:
        probs = verify_report(a.verify)
        print("[AMM] VERIFY problems=%s" % probs)
        return 0 if not probs else 1
    d = build_report(a.out)
    print("[AMM] REPORT=%s verdict=%s counts=%s" % (a.out, d["verdict"], d["counts"]))
    for c in d["payload"]["checks"]:
        print("  %-34s %s" % (c["id"], "PASS" if c["ok"] else "FAIL"))
    for m in d["payload"]["models"]:
        print("  %-14s %-6s manny=%-14s cov=%.2f limbs=%s reasons=%s"
              % (m["key"], m["verdict"], m.get("manny_level", "-"),
                 m.get("manny_coverage", 0), m.get("manny_limb_chains", "-"),
                 ",".join(m.get("reasons", []))))
    return 0 if d["verdict"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())

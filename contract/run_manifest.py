# -*- coding: utf-8 -*-
"""contract/run_manifest.py — 017-F handoff 指纹链（run_manifest.jsonl）。

课程方案第五章口径：每次阶段交接走 emit(stage, obj)：
  规范化 JSON（排序键、去运行态字段）→ SHA-256 → 落 ir_<stage>_<hash8>.json
  → 追加 run_manifest.jsonl（stage/hash/producer/timestamp/parent_hash）
replay(run_id, upto_stage)：沿 parent_hash 链逐段校验产物完整性，
  任一环节 hash 不符即 FAIL（宪法 V 显性失败）。

本模块是纯数据层：只做指纹/manifest/校验，不做阶段逻辑（重活在 workflow）。
"""
import hashlib
import json
import os
import time

RUNNING_FIELDS = ("status", "notes", "generated_at")


def _canonical(obj):
    """规范化：排序键 + 去运行态字段（与 drama_front.normalize_fingerprint 同口径）。"""

    def strip(o):
        if isinstance(o, dict):
            return {k: strip(v) for k, v in sorted(o.items())
                    if k not in RUNNING_FIELDS}
        if isinstance(o, list):
            return [strip(v) for v in o]
        return o
    return json.dumps(strip(obj), ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"))


def fingerprint(obj):
    return hashlib.sha256(_canonical(obj).encode("utf-8")).hexdigest()


def emit(stage, obj, run_dir, producer="workflow", parent=None):
    """阶段交接：指纹 → ir_<stage>_<hash8>.json → 追加 run_manifest.jsonl。

    parent：上一阶段的 manifest 行（提供时自动链接 parent_hash）。
    返回 manifest 行（含 hash8 与产物路径）。
    """
    fp = fingerprint(obj)
    hash8 = fp[:8]
    ir_path = os.path.join(run_dir, "ir_%s_%s.json" % (stage, hash8))
    os.makedirs(run_dir, exist_ok=True)
    with open(ir_path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    row = {
        "stage": stage,
        "hash": fp,
        "hash8": hash8,
        "producer": producer,
        "timestamp": time.time(),
        "ir_path": os.path.basename(ir_path),
        "parent_hash": parent["hash"] if parent else "",
    }
    with open(os.path.join(run_dir, "run_manifest.jsonl"), "a",
              encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return row


def load_manifest(run_dir):
    """读 run_manifest.jsonl 全部行（按顺序）；文件不存在返回空列表。"""
    path = os.path.join(run_dir, "run_manifest.jsonl")
    if not os.path.isfile(path):
        return []
    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def verify_chain(run_dir, upto_stage=None):
    """重放校验：沿 parent_hash 链逐行核对 IR 产物指纹。

    返回 errors 列表（空=链完整、可重放）；upto_stage 限制校验到某阶段
    （之前的行也参与链校验，遇目标行校验完即止）。
    """
    errors = []
    rows = load_manifest(run_dir)
    parent = ""
    for i, row in enumerate(rows):
        if row.get("parent_hash", "") != parent:
            errors.append("manifest[%d] parent_hash 断链: 期望 %r 实得 %r"
                          % (i, parent, row.get("parent_hash")))
            return errors
        ir_path = os.path.join(run_dir, row.get("ir_path", ""))
        if not os.path.isfile(ir_path):
            errors.append("manifest[%d] IR 产物缺失: %s" % (i, row["ir_path"]))
            return errors
        with open(ir_path, encoding="utf-8") as f:
            obj = json.load(f)
        actual = fingerprint(obj)
        if actual != row["hash"]:
            errors.append("manifest[%d] 指纹不符: %s 与 %s 不一致"
                          % (i, row["hash8"], row["hash"][:8]))
        parent = row["hash"]
        if upto_stage and row["stage"] == upto_stage:
            break
    if not rows and not errors:
        errors.append("run_manifest.jsonl 为空")
    return errors


def latest(run_dir, stage):
    """取指定阶段的最新 approved manifest 行；无则 None。"""
    rows = [r for r in load_manifest(run_dir) if r.get("stage") == stage]
    return rows[-1] if rows else None

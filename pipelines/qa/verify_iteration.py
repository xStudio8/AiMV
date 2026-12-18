# -*- coding: utf-8 -*-
"""Spec-Kit 迭代审计：校验 .specify/specs 的编号/状态/任务/证据与 feature.json 指针。

契约：.specify/specs/005-iteration-audit/contracts/iteration-audit.md（mv-iteration-audit/v1）
只读工具：唯一写操作是 --report 指定的报告；纯 Python，不 import unreal/bpy（宪章原则 II）。

用法（仓库根运行）：
    python Scripts/MV/pipelines/qa/verify_iteration.py [--root <repo>] [--report <path.json>]

exit：0=PASS（无 finding）  1=FAIL（存在 finding）  2=用法/根目录错误
"""
import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone

SCHEMA = "mv-iteration-audit/v1"
RE_FEATURE_DIR = re.compile(r"^([0-9]{3,})-(.+)$")
RE_STATUS = re.compile(r"^\*\*Status\*\*:\s*(.+?)\s*$", re.M)
RE_UNCHECKED = re.compile(r"^\s*- \[ \]", re.M)


def _finding(code, feature, detail):
    return {"code": code, "feature": feature, "detail": detail}


def _read_text(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def _has_files(path):
    for _, _, files in os.walk(path):
        if files:
            return True
    return False


def _is_within(base, candidate):
    try:
        base_norm = os.path.normcase(base)
        return os.path.commonpath([base_norm, os.path.normcase(candidate)]) == base_norm
    except ValueError:  # Windows 不同盘符
        return False


def _audit_feature(root, name, findings):
    specs_root = os.path.join(root, ".specify", "specs")
    base = os.path.join(specs_root, name)
    rel = ".specify/specs/%s" % name

    m = RE_FEATURE_DIR.match(name)
    if not m:
        findings.append(_finding("invalid_feature_dir", rel,
                                 "目录名不符合 <数字>-<slug>：%s" % name))
        return None, None

    number = m.group(1)
    spec_path = os.path.join(base, "spec.md")
    status = ""
    if not os.path.isfile(spec_path):
        findings.append(_finding("missing_spec", rel, "缺少 spec.md"))
    else:
        status_match = RE_STATUS.search(_read_text(spec_path))
        if not status_match:
            findings.append(_finding("missing_status", rel, "spec.md 缺少 **Status**: 行"))
        else:
            status = status_match.group(1).strip()

    completed = status.startswith("Completed")
    plan_path = os.path.join(base, "plan.md")
    tasks_path = os.path.join(base, "tasks.md")
    evidence_dir = os.path.join(base, "evidence")
    has_plan = os.path.isfile(plan_path)
    has_tasks = os.path.isfile(tasks_path)
    has_evidence = os.path.isdir(evidence_dir) and _has_files(evidence_dir)
    unchecked = len(RE_UNCHECKED.findall(_read_text(tasks_path))) if has_tasks else 0

    if completed:
        if not has_plan:
            findings.append(_finding("missing_plan", rel, "Completed 特性缺少 plan.md"))
        if not has_tasks:
            findings.append(_finding("missing_tasks", rel, "Completed 特性缺少 tasks.md"))
        if unchecked:
            findings.append(_finding("unchecked_tasks", rel,
                                     "tasks.md 仍有 %d 个未勾项" % unchecked))
        if not has_evidence:
            findings.append(_finding("missing_evidence", rel,
                                     "Completed 特性缺少非空 evidence/"))

    feature = {
        "id": number,
        "dir": rel,
        "status": status,
        "completed": completed,
        "has_plan": has_plan,
        "has_tasks": has_tasks,
        "has_evidence": has_evidence,
        "unchecked_tasks": unchecked,
    }
    return number, feature


def _audit_feature_pointer(root, findings):
    specs_root = os.path.abspath(os.path.join(root, ".specify", "specs"))
    pointer = os.path.join(root, ".specify", "feature.json")
    if not os.path.isfile(pointer):
        return  # 每 checkout 本地指针；缺失（CI）合法
    try:
        data = json.loads(_read_text(pointer))
    except ValueError as exc:
        findings.append(_finding("invalid_feature_json", ".specify/feature.json",
                                 "不是合法 JSON：%s" % exc))
        return
    target = data.get("feature_directory") if isinstance(data, dict) else None
    if not isinstance(target, str) or not target.strip():
        findings.append(_finding("invalid_feature_json", ".specify/feature.json",
                                 "缺少 feature_directory"))
        return
    resolved = os.path.abspath(os.path.join(root, target))
    if not _is_within(specs_root, resolved):
        findings.append(_finding("feature_pointer_outside_specs", ".specify/feature.json",
                                 "指向 .specify/specs 之外：%s" % target))
        return
    if not os.path.isdir(resolved):
        findings.append(_finding("dangling_feature_pointer", ".specify/feature.json",
                                 "指向不存在的目录：%s" % target))


def audit(root):
    findings = []
    features = []
    candidates = []
    numbers = {}

    specs_root = os.path.join(root, ".specify", "specs")
    if not os.path.isdir(specs_root):
        findings.append(_finding("missing_specs_root", ".specify/specs",
                                 "目录不存在或不是目录"))
    else:
        for name in sorted(os.listdir(specs_root)):
            if not os.path.isdir(os.path.join(specs_root, name)):
                continue
            number, feature = _audit_feature(root, name, findings)
            if feature is None:
                continue
            numbers.setdefault(number, []).append(feature["dir"])
            features.append(feature)
            if not feature["completed"]:
                candidates.append({"id": feature["id"], "dir": feature["dir"],
                                   "status": feature["status"]})

    for number, dirs in sorted(numbers.items()):
        if len(dirs) > 1:
            findings.append(_finding("duplicate_feature_number", number,
                                     "目录编号重复：%s" % ", ".join(sorted(dirs))))

    _audit_feature_pointer(root, findings)

    features.sort(key=lambda f: (f["id"], f["dir"]))
    candidates.sort(key=lambda c: (c["id"], c["dir"]))
    findings.sort(key=lambda f: (f["code"], f["feature"], f["detail"]))
    completed_count = sum(1 for f in features if f["completed"])

    return {
        "schema": SCHEMA,
        "generated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "verdict": "FAIL" if findings else "PASS",
        "counts": {
            "features": len(features),
            "completed": completed_count,
            "active": len(features) - completed_count,
            "findings": len(findings),
        },
        "findings": findings,
        "features": features,
        "candidates": candidates,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description="Spec-Kit 迭代审计（mv-iteration-audit/v1）")
    default_root = os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))))))
    ap.add_argument("--root", default=default_root, help="仓库根（默认：工具自身位置推导）")
    ap.add_argument("--report", default=None, help="JSON 报告落盘路径（可选）")
    args = ap.parse_args(argv)

    root = os.path.abspath(args.root)
    if not os.path.isdir(root):
        print("[ITERATION_AUDIT] ERROR: root 不存在: %s" % root, file=sys.stderr)
        return 2

    rep = audit(root)
    counts = rep["counts"]
    print("[ITERATION_AUDIT] %s features=%d completed=%d active=%d candidates=%d"
          % (rep["verdict"], counts["features"], counts["completed"],
             counts["active"], len(rep["candidates"])))
    for finding in rep["findings"]:
        print("[ITERATION_AUDIT] FAIL %s %s: %s"
              % (finding["code"], finding["feature"], finding["detail"]))

    if args.report:
        report = os.path.abspath(args.report)
        parent = os.path.dirname(report)
        if parent and not os.path.isdir(parent):
            os.makedirs(parent)
        with open(report, "w", encoding="utf-8") as f:
            json.dump(rep, f, ensure_ascii=False, indent=2)
        print("[ITERATION_AUDIT] report: %s" % report)

    return 1 if rep["findings"] else 0


if __name__ == "__main__":
    sys.exit(main())

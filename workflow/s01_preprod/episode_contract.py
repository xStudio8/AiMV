# -*- coding: utf-8 -*-
"""workflow/s01_preprod/episode_contract.py — episode 契约离线门禁（纯 Python，可无 UE 跑）。

职责：读契约 → 调 contract/episode_checks.validate_episode（唯一规则出处）
→ 写 mv-report/v1 envelope → VERDICT=PASS/FAIL 退出码 0/1。
qa 只读：本脚本不写任何资产。

用法：
    python Scripts/MV/workflow/s01_preprod/episode_contract.py                 # 默认 contract/episode.json
    python Scripts/MV/workflow/s01_preprod/episode_contract.py contract/examples/step3.json
环境变量：
    MV_CONTENT_ROOT  Content/ 目录；提供时对 /Game 资产路径做离线存在性检查
    MV_EPISODE_JSON  默认契约路径（CLI 位置参数优先）
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MV = os.path.dirname(os.path.dirname(HERE))
if MV not in sys.path:
    sys.path.insert(0, MV)

from contract.episode_checks import validate_episode  # noqa: E402
from ue import report  # noqa: E402

DEFAULT_EPISODE = os.environ.get("MV_EPISODE_JSON") or "contract/episode.json"
GENERATOR = "workflow/s01_preprod/episode_contract.py"


def check_episode(path, content_root=None):
    """返回 (verdict, errors, warnings, checks)。供单测与 CLI 共用。"""
    if not os.path.isfile(path):
        return report.VERDICT_FAIL, ["契约文件不存在: %s" % path], [], []
    try:
        with open(path, encoding="utf-8") as f:
            ep = json.load(f)
    except Exception as exc:
        return report.VERDICT_FAIL, ["契约 JSON 无效: %s (%s)" % (path, exc)], [], []
    errors, warnings = validate_episode(ep, content_root=content_root)
    checks = [
        {"name": "episode_required_keys", "level": "INFO" if not errors else "FAIL"},
        {"name": "shot_id_unique_and_pattern", "level": "INFO" if not errors else "FAIL"},
        {"name": "cut_range_alignment", "level": "INFO" if not errors else "FAIL"},
        {"name": "interactions_frame_and_type", "level": "INFO" if not errors else "FAIL"},
        {"name": "transform_keys_order_and_range", "level": "INFO" if not errors else "FAIL"},
    ]
    if warnings:
        checks.append({"name": "root_motion_dual_write_warn", "level": "WARN"})
    verdict = report.VERDICT_FAIL if errors else report.VERDICT_PASS
    return verdict, errors, warnings, checks


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    path = args[0] if args else DEFAULT_EPISODE
    if not os.path.isabs(path):
        path = os.path.join(MV, path)
    content_root = os.environ.get("MV_CONTENT_ROOT") or None

    verdict, errors, warnings, checks = check_episode(path, content_root=content_root)

    payload = {
        "episode": os.path.relpath(path, MV),
        "checks": checks,
        "errors": errors,
        "warnings": warnings,
    }
    from ue.log import log_dir
    out_dir = os.path.join(log_dir(), "qa")
    out_path = os.path.join(out_dir, "episode_contract.json")
    report.write_report(out_path, payload, generator=GENERATOR, verdict=verdict,
                        counts={"ok": sum(1 for c in checks if c["level"] == "INFO"),
                                "warn": len(warnings),
                                "fail": len(errors)})

    for w in warnings:
        print("WARN %s" % w)
    for e in errors:
        print("FAIL %s" % e)
    print("VERDICT=%s episode=%s" % (verdict, os.path.relpath(path, MV)))
    return 0 if verdict == report.VERDICT_PASS else 1


if __name__ == "__main__":
    sys.exit(main())

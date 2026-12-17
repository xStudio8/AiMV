# -*- coding: utf-8 -*-
"""短剧 produce 链驱动：从 drama-plan/v1 一次性产出各阶段任务 JSON。

对标参考项目 stages/produce_mv.py 的工序链思想（05→10 总装）：
  drama_plan.json + (可选) lipsync-manifest/v1
    → d00_Plan / d04_Perf / d05_Voice / d06_Set / d09_Render 任务
    → <out_dir>/drama_tasks/<stage>.json
任何镜头缺绑定/缺帧区间 → 显式失败，不写半成品（对齐 FR-004）。
"""
import argparse
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import plan_link
from plan_link import PlanLinkError  # noqa: F401 (re-export)


def produce(plan_path, out_dir, lipsync_path=None):
    """读取逐镜计划，产出全部阶段任务；返回 {stage: path}。

    lipsync_path 给定时额外产出 d05_Voice_lipsync 口型任务（独立文件，
    不覆盖 plan 派生的 d05_Voice 对白视图）。
    """
    plan = plan_link.load_plan(plan_path)
    lipsync_task = None
    if lipsync_path:
        if not os.path.isfile(lipsync_path):
            raise PlanLinkError("缺口型清单: %s" % lipsync_path)
        with open(lipsync_path, "r", encoding="utf-8") as fh:
            manifest = json.load(fh)
        lipsync_task = plan_link.lipsync_jobs(manifest,
                                              stage="d05_Voice_lipsync")
        problems = plan_link.crosscheck_lipsync(plan, lipsync_task)
        if problems:
            raise PlanLinkError("; ".join(problems))
    out_tasks = os.path.join(out_dir, "drama_tasks")
    written = {}
    for stage in plan_link.STAGE_CONSUMES:
        path = plan_link.write_task(plan_link.stage_tasks(plan, stage), out_tasks)
        written[stage] = path
    if lipsync_task is not None:
        written["d05_Voice:lipsync"] = plan_link.write_task(lipsync_task, out_tasks)
    return written


def main():
    parser = argparse.ArgumentParser(description="短剧阶段任务链")
    parser.add_argument("--plan", required=True)
    parser.add_argument("--out-dir", required=True)
    parser.add_argument("--lipsync", default="")
    args = parser.parse_args()
    try:
        written = produce(args.plan, args.out_dir, args.lipsync or None)
    except (PlanLinkError, OSError, ValueError) as exc:
        raise SystemExit(str(exc))
    for stage in sorted(written):
        print("[TASK] %s -> %s" % (stage, written[stage]))
    return 0


if __name__ == "__main__":
    sys.exit(main())

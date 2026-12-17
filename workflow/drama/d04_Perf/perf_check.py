# -*- coding: utf-8 -*-
"""03 perf 检查：逐镜表演绑定与帧区间一致性。

对齐 drama_tasks 的 d04_Perf 视图（plan_link 产物）：有任务表时逐镜核对
Action 帧区间落在计划帧内；无任务表/无骨架为 WARN（QA 信号不阻断）。
"""
import json
import os
import sys

_HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import bpy  # noqa: E402

import common  # noqa: E402


def _load_plan_shots():
    """读 drama_plan.json 的 shots；缺计划返回 None。"""
    root = common.repo_root()
    path = os.path.join(root, "Assets", "mv", "pro", "drama_plan.json") if root else ""
    if not path or not os.path.isfile(path):
        return None
    with open(path, "r", encoding="utf-8") as fh:
        plan = json.load(fh)
    return plan.get("shots") or None


def main():
    levels = []
    armatures = [o for o in bpy.data.objects if o.type == "ARMATURE"]
    levels.append(("perf_armature", "PASS" if armatures else "WARN",
                   "%d 骨架" % len(armatures)))
    shots = _load_plan_shots()
    if shots is None:
        levels.append(("perf_plan", "WARN", "缺 drama_plan.json，跳过帧对账"))
    else:
        actions = {a.name: (int(a.frames[0]), int(a.frames[-1]))
                   for a in bpy.data.actions
                   if a.frames and a.frames[-1] > a.frames[0]}
        bad = []
        for shot in shots:
            s, e = int(shot["start_frame"]), int(shot["end_frame"])
            for name, (a0, a1) in actions.items():
                if a0 < s or a1 > e + 1:  # 允许 1 帧缓冲
                    bad.append("%s [%d,%d]∉[%d,%d]" % (name, a0, a1, s, e))
        if bad:
            levels.append(("perf_frames", "FAIL", "%d 个 Action 越界: %s"
                           % (len(bad), "; ".join(bad[:3]))))
        else:
            levels.append(("perf_frames", "PASS",
                           "%d Action 全部落在计划帧区间内" % len(actions)))
    common.finish("03_perf", levels, {"mode": "check"}, suffix="check")


if __name__ == "__main__":
    main()

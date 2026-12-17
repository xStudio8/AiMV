# -*- coding: utf-8 -*-
"""MV 出片前置检查：handoff 离线校验 + 只读 doctor 报告，绝不启动 Blender。

模块功能：校验 handoff 清单并只读 Blender 落盘的 doctor 报告，缺失或失败即拒绝出片。
"""
import os

from contract.handoff import validate_handoff
from ue import report as mv_report


class PreflightError(RuntimeError):
    pass


def check_handoff(handoff):
    problems = validate_handoff(handoff)
    if problems:
        raise PreflightError("; ".join(problems))
    return True


def check_cache(proj_root, skip=False, caller="pipeline"):
    """读 Blender 落盘的 doctor 报告；没有报告就拒绝，不自己跑 Blender。"""
    if skip:
        return True
    log_dir = os.path.join(proj_root, "Saved", "MV", "Log")
    path = mv_report.latest_doctor_report(log_dir)
    if not path:
        raise PreflightError(
            "%s: 没有 Blender doctor 报告，先跑 Blender 侧 --doctor --strict" % caller)
    problems = mv_report.verify_doctor_report(path, expected_root=proj_root)
    if problems:
        raise PreflightError("%s: %s" % (caller, "; ".join(problems)))
    return True

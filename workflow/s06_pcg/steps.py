# -*- coding: utf-8 -*-
"""s06 程序化生成: S6 辅助元素配置 steps.py。

模块功能：PCG 配置的四动作分发（validate/inspect/correct/fix），纯数据不写 UE。
骨架由 workflow/_runner/config_steps.make_config_step 统一提供。
"""
from __future__ import annotations

import os
import sys

_SETUP = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _SETUP not in sys.path:
    sys.path.insert(0, _SETUP)

from workflow._runner.core import step                            # noqa: E402
from workflow._runner.config_steps import make_config_step        # noqa: E402
from workflow.s06_pcg import proc_gen                             # noqa: E402


@step("S6", "程序化生成", "PCG 散布配置合法且在预算内", scene=None)
def s6_pcg(c):
    def validate_data(d):
        if not isinstance(d, dict):
            return False, ["proc_config 根节点必须是对象（schema 应为 scatters/budget）"]
        if "scatters" not in d:
            # 审计 P1：缺 scatters 不能当空数组放行（否则空转 PASS）
            return False, ["proc_config 缺 scatters 字段（schema 应为 scatters/budget）"]
        # 原样传入：validate_scatter 归一缺失/null，与 write_config 复用已有预算一致。
        ok, errs, _ = proc_gen.validate_scatter(d.get("scatters"), d.get("budget"))
        return ok, errs

    return make_config_step(
        c, "proc_config.json", validate_data,
        write_fn=proc_gen.write_config, demands_key="scatters",
        inspect_keys={"valid": None, "total_instances": None,
                      "budget": None, "scatters": []})

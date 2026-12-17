# -*- coding: utf-8 -*-
"""s07 特效: S7 特效配置 steps.py。

模块功能：特效槽位配置的四动作分发（validate/inspect/correct/fix），纯数据不写 UE。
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
from workflow.s07_fx import fx_artist                             # noqa: E402


@step("S7", "特效", "特效槽位合法且 maxLum/alpha 达标", scene=None)
def s7_fx(c):
    def validate_data(d):
        ok, errs = fx_artist.validate_slots(d.get("fx") or [])
        return ok, errs

    return make_config_step(
        c, "fx_config.json", validate_data,
        write_fn=fx_artist.write_config, demands_key="demands",
        inspect_keys={"valid": None, "fx": [], "errors": []})

# -*- coding: utf-8 -*-
"""s08 灯光: S4 灯光配置 steps.py。

模块功能：灯光预设/情绪曲线的四动作分发。validate/inspect 用预设数据层（非 UE 可跑），
correct/fix 在 UE 内调 build.py 写灯光 Actor，非 UE 如实 FAIL 不伪造通过。
"""
from __future__ import annotations

import os
import sys

_SETUP = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _SETUP not in sys.path:
    sys.path.insert(0, _SETUP)

from workflow._runner.core import step               # noqa: E402
from ue.report import VERDICT_PASS, VERDICT_FAIL     # noqa: E402
from contract import light_presets                   # noqa: E402
from contract.paths import SECTIONS_JSON             # noqa: E402

ALLOWED_PRESETS = {t: t for t in ("cold", "neutral", "warm")}


@step("S4", "灯光", "灯光预设合法且情绪曲线可解析", scene="stage")
def s4_light(c):
    def _ue():
        try:
            import unreal
            return unreal
        except ImportError:
            return None

    def _tones():
        """从 sections.json 的 light 字段取情绪曲线（不依赖 UE）。"""
        if not os.path.isfile(SECTIONS_JSON):
            return []
        import json
        with open(SECTIONS_JSON, encoding="utf-8") as f:
            d = json.load(f)
        return [s.get("light") for s in d.get("sections") or [] if s.get("light")]

    def inspect(c):
        presets = []
        try:
            data = light_presets.load()
            # light_presets.json 的 presets 是数组（light_presets.py validate 强制 list）
            presets = sorted(p.get("id", "?") for p in (data or {}).get("presets", []))
        except Exception as e:
            presets = ["<load failed: %s>" % e]
        return VERDICT_PASS, {"presets": presets, "tones": _tones(),
                              "sections": SECTIONS_JSON, "in_ue": _ue() is not None}

    def validate(c):
        data = inspect(c)[1]
        bad = [t for t in data["tones"] if t not in ALLOWED_PRESETS]
        if bad:
            return VERDICT_FAIL, {"error": "未知灯光情绪 %s" % sorted(set(bad)), **data}
        if not data["tones"]:
            return VERDICT_FAIL, {"error": "无情绪曲线（sections.json.light 为空）", **data}
        return VERDICT_PASS, data

    def _apply(c):
        ue = _ue()
        if ue is None:
            return VERDICT_FAIL, {"error": "写灯光需在 UE commandlet 里跑（--step S4 --action correct）"}
        build = os.path.join(_SETUP, "workflow", "s08_light", "build.py")
        ns = {"__file__": build, "__name__": "_s4_correct"}
        with open(build, encoding="utf-8") as f:
            exec(compile(f.read(), build, "exec"), ns)
        return VERDICT_PASS, {"applied": True, "build": build}

    def correct(c):
        return _apply(c)

    def fix(c):
        return _apply(c)

    return {"validate": validate, "inspect": inspect,
            "correct": correct, "fix": fix}

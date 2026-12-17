# -*- coding: utf-8 -*-
"""s10 色彩管理: S10 调色档 steps.py。

模块功能：调色档的四动作分发（validate/inspect/correct/fix），纯数据不写 UE。
输入 sections.json 的 light 情绪曲线，输出 Saved/MV/color_grade.json。
"""
from __future__ import annotations

import os
import sys

_SETUP = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _SETUP not in sys.path:
    sys.path.insert(0, _SETUP)

from workflow._runner.core import step            # noqa: E402
from ue.report import VERDICT_PASS, VERDICT_FAIL  # noqa: E402
from workflow.s10_color import colorist           # noqa: E402
from contract.paths import SECTIONS_JSON, COLOR_GRADE_JSON  # noqa: E402


def _read_json(path):
    import json
    with open(path, encoding="utf-8") as f:
        return json.load(f)


@step("S10", "色彩管理", "调色档 color_grade.json 与主调一致", scene=None)
def s10_color(c):
    """S10 是纯数据步骤：不加载关卡、不写 UE 资产。"""
    override = (c.get("args") or {}).get("sections")

    def inspect(c):
        """返回段落主调占比 + 当前调色档摘要。"""
        src = override or SECTIONS_JSON
        rows = colorist.tone_shares(_read_json(src)) if os.path.isfile(src) else []
        cur = None
        if os.path.isfile(COLOR_GRADE_JSON):
            d = _read_json(COLOR_GRADE_JSON)
            cur = {"tone": d.get("tone"), "song": d.get("song"),
                   "source": d.get("source"), "settings": d.get("settings")}
        return VERDICT_PASS, {"source": src, "tone_shares": rows, "current": cur,
                              "out": COLOR_GRADE_JSON}

    def validate(c):
        data = inspect(c)[1]
        cur = data["current"]
        if not data["tone_shares"]:
            return VERDICT_FAIL, {"error": "无有效段落（light 情绪曲线）",
                                  **data}
        if cur is None:
            return VERDICT_FAIL, {"error": "color_grade.json 不存在，先跑 correct", **data}
        try:
            colorist._selfcheck(cur)
        except AssertionError as e:
            return VERDICT_FAIL, {"error": "调色档自检失败: %s" % e, **data}
        expect = colorist.dominant_tone(data["tone_shares"])
        if cur["tone"] != expect:
            return VERDICT_FAIL, {"error": "主调 %s != 段落主调 %s" % (cur["tone"], expect),
                                  **data}
        return VERDICT_PASS, data

    def correct(c):
        """按情绪曲线生成调色档（与 s11 pp_config.py 的 grade_path 契约一致）。"""
        data = colorist.build(sections_path=override)
        return VERDICT_PASS, {"out": COLOR_GRADE_JSON, "tone": data["tone"],
                              "settings": data["settings"]}

    def fix(c):
        """重建：等价于 correct（s10 无 UE 资产，重建即重新生成 JSON）。"""
        return correct(c)

    return {"validate": validate, "inspect": inspect,
            "correct": correct, "fix": fix}

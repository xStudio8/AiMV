# -*- coding: utf-8 -*-
"""s01 前期: S5 分镜/节奏/音乐对齐 steps.py。

模块功能：前期数据的四动作分发——校验 sections.json、探测节拍、对齐分镜，纯数据不写 UE。
接入 runner 后可用 --step S5 --action validate/inspect/correct/fix 调用。
"""
from __future__ import annotations

import json
import os
import sys

_SETUP = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _SETUP not in sys.path:
    sys.path.insert(0, _SETUP)

from workflow._runner.core import step                 # noqa: E402
from ue.report import VERDICT_PASS, VERDICT_FAIL       # noqa: E402
from contract.paths import SECTIONS_JSON  # noqa: E402
from contract import sections as SC                    # noqa: E402


def _default_sections_path(args):
    return (args or {}).get("sections") or SECTIONS_JSON


@step("S5", "前期:分镜节奏", "sections.json 结构与帧对齐校验", scene=None)
def s5_preprod(c):
    """S5 是纯数据步骤：不加载关卡，不写 UE 资产。"""
    path = _default_sections_path(c.get("args"))

    def _load():
        if not os.path.isfile(path):
            return None, "段落表缺失: %s" % path
        try:
            with open(path, encoding="utf-8") as f:
                d = json.load(f)
        except Exception as e:
            return None, "段落表解析失败: %s" % e
        return d, None

    def inspect(c):
        d, err = _load()
        if err:
            return VERDICT_FAIL, {"error": err, "path": path}
        rows = []
        for s in d.get("sections") or []:
            rows.append({"id": s.get("id"), "start": s.get("start"),
                         "end": s.get("end"), "light": s.get("light"),
                         "cam": s.get("cam")})
        return VERDICT_PASS, {"path": path, "song": d.get("song"),
                              "fps": d.get("fps"), "sections": rows}

    def validate(c):
        data = inspect(c)[1]
        if data.get("error"):
            return VERDICT_FAIL, data
        d, _ = _load()
        errs = SC.validate(d)
        if errs:
            return VERDICT_FAIL, {"error": "; ".join(errs), **data}
        return VERDICT_PASS, data

    def correct(c):
        """帧表对齐：输出每段帧号，供 s09 分镜锁定与 s11 时长门禁消费。"""
        d, err = _load()
        if err:
            return VERDICT_FAIL, {"error": err}
        frames = SC.to_frames(d)
        return VERDICT_PASS, {"path": path, "fps": d.get("fps", 30),
                              "frames": frames,
                              "total_frames": frames[-1][2] if frames else 0}

    def fix(c):
        """S5 无 UE 资产可修；重建帧表即修复。"""
        return correct(c)

    return {"validate": validate, "inspect": inspect,
            "correct": correct, "fix": fix}

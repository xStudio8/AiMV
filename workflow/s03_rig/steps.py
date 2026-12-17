# -*- coding: utf-8 -*-
"""s03 Rig 绑定: S2 绑定完整性 steps.py。

模块功能：校验标准骨架/网格与角色绑定的四动作分发；UE 内 correct/fix 才建资产，
非 UE 环境 inspect/validate 走磁盘契约检查，不伪造 PASS。
"""
from __future__ import annotations

import os
import sys

_SETUP = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _SETUP not in sys.path:
    sys.path.insert(0, _SETUP)

from contract.paths import CONTENT                      # noqa: E402
from workflow._runner.core import step                 # noqa: E402
from ue.report import VERDICT_PASS, VERDICT_FAIL       # noqa: E402

# 标准骨架资产（来自 setup_standard_rig.py 的单一事实源）
DST_DIR = "/Game/Characters/Rig/MMD"
STD_SKELETON = DST_DIR + "/MMD_Standard_Skeleton"
STD_MESH = DST_DIR + "/MMD_Standard_Mesh"


def _asset_exists(game_path):
    rel = game_path.replace("/Game/", "", 1).replace("/", os.sep)
    return os.path.isfile(os.path.join(CONTENT, rel + ".uasset"))


@step("S2", "Rig 绑定", "标准骨架/网格存在且已绑定", scene=None)
def s2_rig(c):
    def _ue():
        try:
            import unreal
            return unreal
        except ImportError:
            return None

    def inspect(c):
        ue = _ue()
        rows = [{"path": p, "disk": _asset_exists(p)} for p in (STD_SKELETON, STD_MESH)]
        if ue is not None:
            rows = [{"path": r["path"],
                     "disk": r["disk"],
                     "ue": bool(ue.EditorAssetLibrary.does_asset_exist(r["path"]))}
                    for r in rows]
        return VERDICT_PASS, {"assets": rows, "in_ue": ue is not None}

    def validate(c):
        data = inspect(c)[1]
        missing = [r["path"] for r in data["assets"]
                   if not (r.get("ue", r["disk"]))]
        if missing:
            return VERDICT_FAIL, {"error": "标准骨架/网格缺失，先跑 correct",
                                  "missing": missing, **data}
        return VERDICT_PASS, data

    def correct(c):
        ue = _ue()
        if ue is None:
            return VERDICT_FAIL, {"error": "建标准骨架需在 UE commandlet 里跑（--step S2 --action correct）"}
        from workflow.s03_rig import setup_standard_rig
        try:
            setup_standard_rig.main()
        except Exception as e:
            return VERDICT_FAIL, {"error": "标准骨架建包失败: %r" % (e,)}
        return validate(c)

    def fix(c):
        """已有绑定仅校验不重建（s03 约束）；缺资产时等价于 correct。"""
        v = validate(c)[0]
        if v == VERDICT_PASS:
            return VERDICT_PASS, {"note": "资产已绑定，仅校验不重建"}
        return correct(c)

    return {"validate": validate, "inspect": inspect,
            "correct": correct, "fix": fix}

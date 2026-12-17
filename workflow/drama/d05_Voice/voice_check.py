# -*- coding: utf-8 -*-
"""04 voice 检查：对白覆盖率（SOUND strip 并集）。

阈值：≥95% PASS / ≥90% WARN / <90% FAIL；无 sequence_editor 为 WARN
（尚未装配对白），对齐开源流程 music 步口径。
"""
import os
import sys

_HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import bpy  # noqa: E402

import common  # noqa: E402


def main():
    levels = []
    sc = bpy.context.scene
    cov, spans = common.strip_union_coverage(sc)
    if cov is None:
        levels.append(("voice_coverage", "WARN", "无 sequence_editor（尚未装配对白）"))
    else:
        levels.append(("voice_coverage", common.coverage_level(cov),
                       "对白并集覆盖率 %.1f%% (%d 段)" % (cov * 100, len(spans))))
    common.finish("04_voice", levels, {"mode": "check"}, suffix="check")


if __name__ == "__main__":
    main()

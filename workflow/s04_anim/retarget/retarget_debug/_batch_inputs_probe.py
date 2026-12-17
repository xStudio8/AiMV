# -*- coding: utf-8 -*-
"""只读: 列出 IKRetargetBatchOperationInputs 的全部属性, 找覆盖开关。"""
# 目录重组: 自动上溯定位 MV 根(含 mv_log.py), 与脚本所在层级无关
import os as _os, sys as _sys
_p = _os.path.dirname(_os.path.abspath(__file__))
while _p and not _os.path.isfile(_os.path.join(_p, 'mv_log.py')):
    _q = _os.path.dirname(_p)
    if _q == _p:
        break
    _p = _q
if _p and _p not in _sys.path:
    _sys.path.insert(0, _p)

import unreal

from mv_log import write_report

L = []
i = unreal.IKRetargetBatchOperationInputs()
L.append("attrs=%s" % [x for x in dir(i) if not x.startswith("_")])
for m in ("get_editor_property_names", "__doc__"):
    L.append("%s=%s" % (m, str(getattr(i, m, ""))[:400]))
r = unreal.IKRetargetBatchOperation
for m in ("run_batch_retarget", "duplicate_and_retarget"):
    f = getattr(r, m, None)
    L.append("%s doc=%s" % (m, (f.__doc__ or "")[:700]))
write_report("_batch_inputs_probe_result.txt", "\n".join(L))

# -*- coding: utf-8 -*-
"""只读诊断: 对比能用的 RTG_Manny_To_MMD_Standard 与新 RTG 的 op 栈/链映射。"""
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


def p(s):
    L.append(str(s))


p("AutoMap enums: %s" % [x for x in dir(unreal) if "AutoMap" in x or "RetargetSourceOrTarget" in x])
p("Retarget op enums: %s" % [x for x in dir(unreal) if "RetargetOp" in x or "Retarget" in x and "Type" in x][:40])

for path in ("/Game/Characters/Rig/MMD/RTG_Manny_To_MMD_Standard",
             "/Game/Characters/Rig/MMD/RTG_Standard_To_FBX_lanruo_Apose"):
    a = unreal.load_asset(path)
    p("=" * 60)
    p("%s -> %s" % (path, bool(a)))
    if not a:
        continue
    try:
        p("  source_ik_rig_asset=%s" % a.get_editor_property("source_ik_rig_asset"))
        p("  target_ik_rig_asset=%s" % a.get_editor_property("target_ik_rig_asset"))
    except Exception as ex:
        p("  rig props EXC %r" % ex)
    c = unreal.IKRetargeterController.get_controller(a)
    p("  num_retarget_ops=%s" % c.get_num_retarget_ops())
    for i in range(c.get_num_retarget_ops()):
        p("    op[%d]=%s" % (i, c.get_op_name(i)))
    for n in ("Spine", "Head", "LeftArm", "RightArm", "LeftLeg", "RightLeg"):
        p("    chain %-9s -> %r" % (n, c.get_source_chain(n)))
    try:
        st = c.get_all_chain_settings()
        p("  chain settings=%d" % len(st))
        for s in st[:8]:
            p("    %s" % str(s)[:200])
    except Exception as ex:
        p("  chain settings EXC %r" % ex)

p("=" * 60)
rtg = unreal.load_asset("/Game/Characters/Rig/MMD/RTG_Standard_To_FBX_lanruo_Apose")
c = unreal.IKRetargeterController.get_controller(rtg)
for n in ("Spine", "LeftArm", "LeftLeg"):
    try:
        r = c.set_source_chain(n, n)
        p("set_source_chain(%s,%s) -> %r ; get=%r" % (n, n, r, c.get_source_chain(n)))
    except Exception as ex:
        p("set_source_chain(%s) EXC %r" % (n, ex))
try:
    c.add_default_ops()
    p("add_default_ops OK, num_ops=%s" % c.get_num_retarget_ops())
except Exception as ex:
    p("add_default_ops EXC %r" % ex)
for n in ("Spine", "LeftArm", "LeftLeg"):
    try:
        r = c.set_source_chain(n, n)
        p("after ops set(%s) -> %r ; get=%r" % (n, r, c.get_source_chain(n)))
    except Exception as ex:
        p("after ops set(%s) EXC %r" % (n, ex))
p("NOTE: 诊断用, 未保存")
write_report("_rtg_mapping_probe_result.txt", "\n".join(L))

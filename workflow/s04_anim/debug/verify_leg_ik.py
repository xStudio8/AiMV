# -*- coding: utf-8 -*-
"""探针: 4 个 MMDPmxConstraint 节点副本的完整归属路径"""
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

import io
import os

import unreal

from mv_log import report_path
OUT = report_path("verify_leg_ik_result.txt")
lines = []


def p(m):
    lines.append(str(m))


def flush():
    with io.open(OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


abp = unreal.EditorAssetLibrary.load_asset(
    "/Game/Character/LanYing/Rig/ABP_Post_LanYing")
pkg_name = abp.get_outermost().get_name()
gen = abp.generated_class()
p("generated class: %s" % (gen.get_name() if gen else "None"))
flush()

for obj in unreal.ObjectIterator():
    try:
        if obj.get_outermost().get_name() != pkg_name:
            continue
    except Exception:
        continue
    if obj.get_class().get_name() != "MMDPmxConstraintAnimGraphNode":
        continue
    node = obj.get_editor_property("node")
    chains = len(node.get_editor_property("ik_chains"))
    ia = list(node.get_editor_property("ik_alpha"))
    try:
        path = obj.get_full_name()
    except Exception:
        path = "?"
    p("path: %s" % path)
    p("   chains=%d ik_alpha=%s" % (chains, ia))
    flush()

# 生成类 CDO 视角: 试取 SKEL 类里的节点模板
try:
    cdo = unreal.get_default_object(gen)
    p("CDO: %s" % cdo.get_full_name())
except Exception as e:
    p("CDO fail: %s" % e)
flush()
print("[VerifyLegIK] done")

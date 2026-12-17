# -*- coding: utf-8 -*-
"""
关闭两个模型 ABP 的全部腿部/身体 IK (ik_alpha 每链置 0)
适用: 全 FK 数据, 按作者指引在 ABP 中关闭 IK
策略: 对每个 ABP 先编译 -> 修改所有 MMDPmxConstraintAnimGraphNode 的 ik_alpha -> 直接保存(不再编译)
"""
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
OUT = report_path("disable_leg_ik_result.txt")
lines = []


def p(m):
    lines.append(str(m))


def flush():
    with io.open(OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


ABPS = [
    "/Game/Character/LanYing/Rig/ABP_Post_LanYing",
    "/Game/Character/LanRuo/Rig/ABP_Post_lanruo_Apose",
]


def all_ik_nodes(abp):
    out = []
    for obj in unreal.ObjectIterator():
        try:
            if obj.get_outermost().get_name() != abp.get_outermost().get_name():
                continue
        except Exception:
            continue
        if obj.get_class().get_name() != "MMDPmxConstraintAnimGraphNode":
            continue
        node = obj.get_editor_property("node")
        if len(node.get_editor_property("ik_chains")) == 0:
            continue
        out.append(obj)
    return out


for ABP_PATH in ABPS:
    p("=" * 50)
    p("ABP: %s" % ABP_PATH)
    abp = unreal.EditorAssetLibrary.load_asset(ABP_PATH)
    if not abp:
        p("  NOT FOUND")
        flush()
        continue

    # 1. 先编译(用当前主图数据刷新生成类)
    try:
        unreal.BlueprintEditorLibrary.compile_blueprint(abp)
        p("  compile OK")
    except Exception as e:
        p("  compile fail: %s" % e)
    flush()

    # 2. 修改所有 IK 节点(cycles>0)
    targets = all_ik_nodes(abp)
    p("  IK 节点(含链)副本数: %d" % len(targets))
    for obj in targets:
        node = obj.get_editor_property("node")
        n = len(node.get_editor_property("ik_chains"))
        old = list(node.get_editor_property("ik_alpha"))
        node.set_editor_property("ik_alpha", [0.0] * n)
        obj.set_editor_property("node", node)
        try:
            obj.modify()
        except Exception:
            pass
        chk = list(obj.get_editor_property("node").get_editor_property("ik_alpha"))
        p("    %s | %s -> 读回 %s" % (
            obj.get_full_name().split(":")[-1], old, chk))
    flush()

    # 3. 直接保存, 不再编译
    ok = unreal.EditorAssetLibrary.save_asset(ABP_PATH, only_if_is_dirty=False)
    p("  saved: %s" % ok)
    flush()

print("[DisableLegIK] done")

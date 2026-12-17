# -*- coding: utf-8 -*-
"""探针: 仅两个 ABP 的 IK 权重状态 (最小化加载)"""
import io
import os

import unreal

OUT = os.path.join(unreal.Paths.convert_relative_path_to_full(
    unreal.Paths.project_saved_dir()), "probe_abps_result.txt")
lines = []


def p(m):
    lines.append(str(m))


def flush():
    with io.open(OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


ABPS = ["/Game/Character/LanYing/Rig/ABP_Post_LanYing",
        "/Game/Character/LanRuo/Rig/ABP_Post_lanruo_Apose"]

for abp_path in ABPS:
    p("### %s" % abp_path)
    flush()
    abp = unreal.EditorAssetLibrary.load_asset(abp_path)
    if not abp:
        p("  NOT FOUND")
        flush()
        continue
    pkg = abp.get_outermost().get_name()
    found = False
    for obj in unreal.ObjectIterator():
        try:
            if obj.get_outermost().get_name() != pkg:
                continue
        except Exception:
            continue
        if obj.get_class().get_name() != "MMDPmxConstraintAnimGraphNode":
            continue
        full = obj.get_full_name()
        if "AnimGraph" not in full:
            continue
        node = obj.get_editor_property("node")
        chains = node.get_editor_property("ik_chains")
        ia = list(node.get_editor_property("ik_alpha"))
        full = obj.get_full_name()
        outer = full.split(":", 1)[1] if ":" in full else full
        p("  [%s] chains=%d ik_alpha=%s" % (outer, len(chains), ia))
        found = True
    if not found:
        p("  (无 AnimGraph IK 节点)")
    flush()

print("[ProbeABPs] done")

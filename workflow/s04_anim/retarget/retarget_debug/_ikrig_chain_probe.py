# -*- coding: utf-8 -*-
"""诊断: 为什么目标 IKRig 只保留 2/6 条链。全部只读/不保存。"""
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


skel = unreal.load_asset("/Game/Characters/NPR/FBX/lanruo_Apose/lanruo_Apose_Skeleton")
try:
    tree = skel.get_editor_property("bone_tree")
    names = []
    for t in tree:
        for prop in ("name", "bone_name"):
            try:
                names.append(str(t.get_editor_property(prop)))
                break
            except Exception:
                continue
    p("skeleton bones=%d" % len(names))
    for b in ("センター", "上半身", "首", "頭", "左肩", "左腕", "左ひじ", "左手首",
              "右肩", "右腕", "右ひじ", "右手首", "左足", "左ひざ", "左足首",
              "右足", "右ひざ", "右足首"):
        p("  bone %s = %s" % (b, b in names))
except Exception as e:
    p("bone_tree ERR %r" % e)

rig = unreal.load_asset("/Game/Characters/Rig/MMD/IKR_FBX_lanruo_Apose")
try:
    ctl = unreal.IKRigController.get_controller(rig)
    p("before chains = %s" % [
        str(c.get_editor_property("chain_name")) for c in ctl.get_retarget_chains()])
    for c in list(ctl.get_retarget_chains()):
        ctl.remove_retarget_chain(str(c.get_editor_property("chain_name")))
    p("after clear = %d" % len(ctl.get_retarget_chains()))

    DEF = [("Spine", "上半身", "首"), ("Head", "首", "頭"),
           ("LeftArm", "左肩", "左手首"), ("RightArm", "右肩", "右手首"),
           ("LeftLeg", "左足", "左足首"), ("RightLeg", "右足", "右足首")]
    for n, s, e in DEF:
        try:
            r = ctl.add_retarget_chain(n, s, e, n + "_goal")
            p("add %-9s ret=%-10r count=%d" % (n, r, len(ctl.get_retarget_chains())))
        except Exception as ex:
            p("add %-9s EXC %r" % (n, ex))
    p("final chains = %s" % [
        (str(c.get_editor_property("chain_name")),
         str(c.get_editor_property("start_bone")),
         str(c.get_editor_property("end_bone")))
        for c in ctl.get_retarget_chains()])
except Exception as e:
    p("IKRig ERR %r" % e)

p("NOTE: 诊断用, 未保存, 不会改磁盘资产")
write_report("_ikrig_chain_probe_result.txt", "\n".join(L))

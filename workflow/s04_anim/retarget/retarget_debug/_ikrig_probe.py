# -*- coding: utf-8 -*-
"""只读探针: 核对 Morph Target 真实数量, 并查清 IKRig / IKRetargeter 的 Python 接口。"""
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


mesh = unreal.load_asset("/Game/Characters/NPR/FBX/lanruo_Apose/lanruo_Apose")
if mesh:
    try:
        names = mesh.get_all_morph_target_names()
        p("get_all_morph_target_names = %d : %s" % (len(names), list(names)[:10]))
    except Exception as e:
        p("get_all_morph_target_names ERR %r" % e)

anim = unreal.load_asset("/Game/Characters/NPR/FBX/lanruo_Apose/侠客行-all_bone_anim")
if anim:
    p("anim curve-ish props: " + ", ".join(
        x for x in dir(anim) if "curve" in x.lower() or "raw" in x.lower())[:500])

rig = unreal.load_asset("/Game/Characters/Rig/MMD/IKR_MMD_Standard")
p("source IKRig = %s" % (rig.get_class().get_name() if rig else None))
if rig:
    try:
        p("  preview_mesh = %s" % rig.get_editor_property("preview_mesh").get_path_name())
    except Exception as e:
        p("  preview_mesh ERR %r" % e)
    try:
        ctl = unreal.IKRigController.get_controller(rig)
        p("  controller = %s" % ctl.get_class().get_name())
        p("  chain methods: " + ", ".join(
            x for x in dir(ctl) if "chain" in x.lower())[:900])
        for fn in ("get_retarget_chains", "get_chain_names", "get_all_chain_names"):
            f = getattr(ctl, fn, None)
            if f:
                try:
                    v = f()
                    p("  %s -> %d : %s" % (fn, len(v), list(v)[:10]))
                except Exception as e:
                    p("  %s ERR %r" % (fn, e))
    except Exception as e:
        p("  controller ERR %r" % e)

p("IKRetargeterController: " + ", ".join(
    x for x in dir(unreal.IKRetargeterController) if not x.startswith("_"))[:1100])
p("IKRetargetBatchOperation: " + ", ".join(
    x for x in dir(unreal.IKRetargetBatchOperation) if not x.startswith("_"))[:700])

write_report("_ikrig_probe_result.txt", "\n".join(L))

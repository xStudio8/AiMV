# -*- coding: utf-8 -*-
"""探测脚本 v2: 防御式探测标准骨架骨骼名 + IKRig/Retargeter Python API"""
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

import io
import sys

_lines = []


def p(msg):
    _lines.append(str(msg))
    try:
        unreal.log(msg)
    except Exception:
        pass


def dump_api(cls, label):
    p("[probe] API %s:" % label)
    try:
        for m in sorted(dir(cls)):
            if not m.startswith("_"):
                p("  %s" % m)
    except Exception as e:
        p("  fail: %s" % e)


def dump_bones(path):
    mesh = unreal.load_asset(path)
    if mesh is None:
        p("[probe] MESH NOT FOUND: %s" % path)
        return
    try:
        skel = mesh.get_editor_property("skeleton")
        p("[probe] mesh=%s skeleton=%s" % (path, skel.get_path_name() if skel else None))
        if skel is None:
            return
        for attr in ("bone_names", "bone_tree", "reference_skeleton", "bone_hierarchy"):
            try:
                v = skel.get_editor_property(attr)
                p("[probe] skel.%s -> %r" % (attr, v if not hasattr(v, "__len__") else (type(v).__name__, len(v))))
            except Exception as e:
                p("[probe] skel.%s fail: %s" % (attr, e))
        # AnimSequence 路线: 取该骨架上一支动画的骨轨名
        ar = unreal.AssetRegistryHelpers.get_asset_registry()
        anims = ar.get_assets_by_class(unreal.TopLevelAssetPath("/Script/Engine", "AnimSequence"), True)
        for a in anims:
            obj = a.get_asset()
            try:
                if obj.get_editor_property("skeleton") == skel:
                    names = obj.get_bone_track_names() if hasattr(obj, "get_bone_track_names") else []
                    p("[probe] via anim %s bone_track_count=%d" % (a.asset_name, len(names)))
                    p("[probe] BONES: %s" % ",".join(str(n) for n in names))
                    break
            except Exception:
                continue
    except Exception as e:
        p("[probe] dump_bones fail %s: %s" % (path, e))


def dump_ikrig(path):
    rig = unreal.load_asset(path)
    if rig is None:
        p("[probe] IKRIG NOT FOUND: %s" % path)
        return
    try:
        pm = rig.get_editor_property("preview_mesh")
        p("[probe] %s preview_mesh=%s" % (path, pm.get_path_name() if pm else None))
        try:
            chains = rig.get_editor_property("retarget_chains")
            for c in chains:
                p("[probe] chain: %s start=%s end=%s" % (
                    c.get_editor_property("chain_name"),
                    c.get_editor_property("start_bone"),
                    c.get_editor_property("end_bone")))
        except Exception as e:
            p("[probe] chains via property fail: %s" % e)
        try:
            ctl = unreal.IKRigController.get_controller(rig)
            chains = ctl.get_retarget_chains()
            for c in chains:
                p("[probe] ctl chain: %s start=%s end=%s" % (
                    c.get_editor_property("chain_name"),
                    c.get_editor_property("start_bone"),
                    c.get_editor_property("end_bone")))
            p("[probe] IKRigController methods ok; get_retarget_chains n=%d" % len(chains))
        except Exception as e:
            p("[probe] IKRigController fail: %s" % e)
    except Exception as e:
        p("[probe] dump_ikrig fail: %s" % e)


dump_bones("/Game/Characters/Rig/MMD/MMD_Standard_Mesh")
dump_ikrig("/Game/Characters/Mannequins/Rigs/IK_Mannequin")
dump_ikrig("/Game/Characters/NPR/LanRuo/Rig/IKR_lanruo_Apose")

dump_api(unreal.IKRigController, "IKRigController")
dump_api(unreal.IKRetargeterController, "IKRetargeterController")
p("[probe] DONE")
from mv_log import report_path
with io.open(report_path("_probe_out.txt"), "w", encoding="utf-8") as f:
    f.write("\n".join(_lines))

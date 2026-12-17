# -*- coding: utf-8 -*-
"""验证: overwrite_existing_files=True 是否真的覆盖同名产物。"""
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


ROOT = "/Game/Characters/Motions/_RTG_Probe"
SRC = "/Game/Animations/GASP/Animations/Walk/M_Neutral_Walk_Loop_F"
ar = unreal.AssetRegistryHelpers.get_asset_registry()
p("before=%s" % [str(x) for x in unreal.EditorAssetLibrary.list_assets(ROOT, False, False)])

inp = unreal.IKRetargetBatchOperationInputs()
inp.assets_to_retarget = [ar.get_asset_by_object_path("%s.%s" % (SRC, SRC.rsplit("/", 1)[-1]))]
inp.source_mesh = unreal.load_asset("/Game/Characters/Mannequins/Meshes/SKM_Manny")
inp.target_mesh = unreal.load_asset("/Game/Characters/Rig/MMD/MMD_Standard_Mesh")
inp.ik_retarget_asset = unreal.load_asset("/Game/Characters/Rig/MMD/RTG_Manny_To_MMD_Standard")
inp.target_path = ROOT
try:
    inp.set_editor_property("overwrite_existing_files", True)
    p("overwrite_existing_files=%s" % inp.get_editor_property("overwrite_existing_files"))
except Exception as ex:
    p("set EXC %r" % ex)
try:
    res = unreal.IKRetargetBatchOperation.run_batch_retarget(inp)
    p("results=%s" % [str(x.asset_name) for x in res])
except Exception as ex:
    p("retarget EXC %r" % ex)
unreal.EditorAssetLibrary.save_directory(ROOT, True)
p("after=%s" % [str(x) for x in unreal.EditorAssetLibrary.list_assets(ROOT, False, False)])
write_report("_overwrite_probe_result.txt", "\n".join(L))

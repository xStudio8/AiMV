# -*- coding: utf-8 -*-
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

PATHS = [
    "/Game/Characters/Motions/Retargeted_GASP",
    "/Game/Characters/Motions/Retargeted_GASP/M_Neutral_Walk_Loop_F",
    "/Game/Animations/GASP/Animations/Walk/M_Neutral_Walk_Loop_F",
    "/Game/MV/Motions/侠客行/侠客行-all",
    "/Game/MV/Motions/侠客行/侠客行_镜头",
    "/Game/Motions/Retargeted_GASP/M_Neutral_Walk_Loop_F",
]

lines = []
for p in PATHS:
    try:
        lines.append("%s | asset=%s dir=%s" % (
            p,
            unreal.EditorAssetLibrary.does_asset_exist(p),
            unreal.EditorAssetLibrary.does_directory_exist(p),
        ))
    except Exception as e:
        lines.append("%s | ERR %r" % (p, e))

write_report("_motion_path_probe_result.txt", "\n".join(lines))

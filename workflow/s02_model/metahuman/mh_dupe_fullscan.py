# -*- coding: utf-8 -*-
"""全量 _N 资产引用扫描: 对指定目录的每个 _N 资产查引用, 输出零引用清单。"""
import json
import os
import sys

import unreal

_HERE = os.path.dirname(os.path.abspath(__file__))
_PROJ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.dirname(_HERE)))))
sys.path.insert(0, os.path.join(_PROJ, "Scripts", "MV"))
from mv_log import report_path, write_report  # noqa: E402

DIRS = ["/Game/Icons", "/Game/Movies", "/Game/ParagonWraith",
        "/Game/ParagonPhase", "/Game/ParagonSunWukong", "/Game/ParagonSparrow",
        "/Game/AnimationSample", "/Game/Characters", "/Game/MMDToonRebuild",
        "/Game/Animation"]

ar = unreal.AssetRegistryHelpers.get_asset_registry()
ar.scan_paths_synchronous(["/Game/Icons", "/Game/Movies", "/Game/ParagonWraith",
                           "/Game/ParagonPhase", "/Game/ParagonSunWukong",
                           "/Game/ParagonSparrow", "/Game/AnimationSample",
                           "/Game/Characters", "/Game/MMDToonRebuild",
                           "/Game/Animation"], True)

summary = {}
zero_ref = []
for d in DIRS:
    items = ar.get_assets_by_path(d, recursive=True) or []
    dupes = []
    for i in items:
        name = str(i.asset_name)
        pkg = str(i.package_name)
        m = name.rsplit("_", 1)
        if len(m) == 2 and m[1].isdigit() and m[0]:
            dupes.append(pkg)
    refd = 0
    err = 0
    for p in dupes:
        try:
            refs = ar.get_referencers(p, unreal.AssetRegistryDependencyOptions())
            if len(refs) > 0:
                refd += 1
            else:
                zero_ref.append(p)
        except Exception:
            err += 1
    summary[d] = {"total": len(dupes), "referenced": refd,
                  "zero_ref": len(dupes) - refd, "errors": err}
    unreal.log("SCAN %s total=%d refd=%d zero=%d err=%d" % (
        d, len(dupes), refd, len(dupes) - refd, err))

out = {"summary": summary, "zero_ref": zero_ref}
jpath = report_path("mh_dupe_fullscan_result.json")
with open(jpath, "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=1, default=str)
unreal.log("FULLSCAN DONE zero_ref_total=%d" % len(zero_ref))
print(json.dumps({"summary": summary, "zero_ref_total": len(zero_ref)}, default=str))

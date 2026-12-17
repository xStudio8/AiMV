# -*- coding: utf-8 -*-
"""最小化探测: get_referencers 在 commandlet 下的真实异常与正确签名。"""
import os
import time
import sys

import unreal

_HERE = os.path.dirname(os.path.abspath(__file__))
_PROJ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.dirname(_HERE)))))
sys.path.insert(0, os.path.join(_PROJ, "Scripts", "MV"))

ar = unreal.AssetRegistryHelpers.get_asset_registry()
# 找一个确定存在的资产
target = "/Game/Animation/DefaultAnimBoneCompressionSettings"
results = {"dir_has": [m for m in dir(ar) if "referencer" in m.lower()]}
for args in [
    (target,),
    (target, False),
    (target, True),
    (target, False, False),
]:
    try:
        r = ar.get_referencers(*args)
        results["ok:%s" % (str(args),)] = str(r)[:200]
    except Exception as e:
        results["fail:%s" % (str(args),)] = "%s: %s" % (
            type(e).__name__, str(e)[:200])
# 同时探测注册表里到底有没有这个资产
try:
    results["exists_in_registry"] = len(
        ar.get_assets_by_path("/Game/Animation", recursive=True))
except Exception as e:
    results["exists_in_registry"] = repr(e)[:200]

out = json.dumps(results, ensure_ascii=False, indent=1, default=str) if False else results
jpath = os.path.join(_PROJ, "Saved", "MV", "Log", time.strftime("%Y%m%d"),
                      "s02_model", "mh_ref_probe.txt")
os.makedirs(os.path.dirname(jpath), exist_ok=True)
with open(jpath, "w", encoding="utf-8") as f:
    for k, v in out.items():
        f.write("%s = %s\n" % (k, v))
unreal.log("PROBE-DONE %s" % results.get("dir_has"))
print(json.dumps(out, default=str, ensure_ascii=False))

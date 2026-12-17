# -*- coding: utf-8 -*-
"""探测 reference_options 对象的正确构造方式。"""
import os
import time
import unreal

_HERE = os.path.dirname(os.path.abspath(__file__))
_PROJ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.dirname(_HERE)))))

target = "/Game/Animation/DefaultAnimBoneCompressionSettings"
ar = unreal.AssetRegistryHelpers.get_asset_registry()
out = {}

# 1) 找 options 类
out["option_classes"] = [n for n in dir(unreal)
                         if "referenceoption" in n.lower()
                         or "dependencyoption" in n.lower()]

# 2) 逐个尝试构造并调用
results = {}
for cls_name in out["option_classes"]:
    try:
        opts = getattr(unreal, cls_name)()
        r = ar.get_referencers(target, opts)
        results[cls_name] = "OK -> %d refs" % len(r)
    except Exception as e:
        results[cls_name] = "fail: %s" % repr(e)[:120]
out["attempts"] = results

# 3) 直接看 get_referencers 的文档字符串
try:
    out["doc"] = ar.get_referencers.__doc__[:500]
except Exception as e:
    out["doc"] = repr(e)

path = os.path.join(_PROJ, "Saved", "MV", "Log", time.strftime("%Y%m%d"),
                     "s02_model", "mh_ref_probe2.txt")
os.makedirs(os.path.dirname(path), exist_ok=True)
with open(path, "w", encoding="utf-8") as f:
    for k, v in out.items():
        f.write("%s = %s\n" % (k, v))
print("ATTEMPTS:", results)
print("DOC:", out.get("doc", "")[:300])

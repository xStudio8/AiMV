# -*- coding: utf-8 -*-
import os, unreal, json

OUT = {}
RIGS = [
    "/Game/Characters/NPR/iva/IK_iva_Mannequin.IK_iva_Mannequin",
    "/Game/Characters/Mannequins/Rigs/IK_Mannequin.IK_Mannequin",
    "/Game/Characters/Mannequin_UE4/Rigs/IK_UE4_Mannequin.IK_UE4_Mannequin",
]

for p in RIGS:
    d = {"path": p}
    a = unreal.load_asset(p)
    if not a:
        d["error"] = "not found"
        OUT[p] = d
        continue
    d["class"] = a.get_class().get_name()
    attrs = [x for x in dir(a) if any(k in x.lower() for k in ("chain", "retarget", "skeleton", "bone"))]
    d["candidate_attrs"] = attrs[:60]
    for prop in ("retarget_chains", "bone_chains", "chains", "retarget_definition", "chain_settings"):
        try:
            v = a.get_editor_property(prop)
            d["prop:" + prop] = (type(v).__name__, str(v)[:200])
        except Exception as e:
            d["prop:" + prop] = "ERR " + str(e)[:100]
    # 尝试 IKRig 函数式 API
    for fn in ("get_retarget_chains", "get_bone_chains", "get_chains"):
        if hasattr(a, fn):
            try:
                v = getattr(a, fn)()
                d["fn:" + fn] = (type(v).__name__, str(v)[:300])
            except Exception as e:
                d["fn:" + fn] = "ERR " + str(e)[:100]
    OUT[p] = d

with open(os.path.join(os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                   "..", "..", "..", "..", "..", "..")),
                       "Saved", "MV", "Log", "20261105", "_probe_ikr_chains.txt"), "w", encoding="utf-8") as f:
    f.write(json.dumps(OUT, ensure_ascii=False, indent=2))

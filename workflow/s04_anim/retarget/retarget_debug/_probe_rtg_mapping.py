# -*- coding: utf-8 -*-
import os, unreal, json

OUT = {}

def try_props(o, names):
    r = {}
    for n in names:
        try:
            v = o.get_editor_property(n)
            r[n] = (type(v).__name__, str(v)[:600])
        except Exception as e:
            r[n] = "ERR " + str(e)[:80]
    return r

rtg = unreal.load_asset("/Game/Characters/NPR/iva/RTG_iva.RTG_iva")
OUT["rtg_props"] = try_props(rtg, [
    "chain_mapping", "chain_map", "retarget_chain_map", "chain_settings",
    "source_ik_rig", "target_ik_rig", "source_preview_mesh", "target_preview_mesh",
])

# 找 IKRigController / 编辑器子系统
for cls_name in ("IKRigController", "IKRigEditorSubsystem", "IKRetargeterController"):
    cls = getattr(unreal, cls_name, None)
    if cls is None:
        OUT[cls_name] = "class not exposed"
        continue
    OUT[cls_name] = {
        "methods": [m for m in dir(cls) if any(k in m.lower() for k in ("chain", "get_", "controller"))][:50],
    }
    try:
        ctrl = unreal.get_editor_subsystem(cls)
        OUT[cls_name]["subsystem_ok"] = str(ctrl)
    except Exception as e:
        OUT[cls_name]["subsystem_err"] = str(e)[:120]

# 尝试常见的 controller 获取方式
for expr, code in [
    ("get_controller", lambda: unreal.IKRigController.get_controller(unreal.load_asset("/Game/Characters/NPR/iva/IK_iva_Mannequin.IK_iva_Mannequin"))),
    ("get_ik_rig_controller", lambda: unreal.IKRigController.get_ik_rig_controller(unreal.load_asset("/Game/Characters/NPR/iva/IK_iva_Mannequin.IK_iva_Mannequin"))),
]:
    try:
        if hasattr(unreal, "IKRigController") and hasattr(unreal.IKRigController, expr.split("get_")[-1] if False else "__init__"):
            pass
        c = code()
        OUT["controller_" + expr] = str(c)
        if c:
            OUT["controller_chains"] = str(c.get_retarget_chains())[:800]
    except Exception as e:
        OUT["controller_" + expr] = "ERR " + str(e)[:150]

with open(os.path.join(os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                   "..", "..", "..", "..", "..", "..")),
                       "Saved", "MV", "Log", "20261105", "_probe_rtg_mapping.txt"), "w", encoding="utf-8") as f:
    f.write(json.dumps(OUT, ensure_ascii=False, indent=2))

# -*- coding: utf-8 -*-
import os, unreal, json

# <工程根>（本文件在 workflow/s04_anim/retarget/retarget_debug/ 下，上溯 5 级到 Scripts/MV）
_PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                             "..", "..", "..", "..", "..", ".."))

OUT = {}

def rig_info(path):
    d = {"path": path}
    a = unreal.load_asset(path)
    if not a:
        d["error"] = "not found"
        return d
    c = unreal.IKRigController.get_controller(a)
    d["preview_mesh"] = str(c.get_skeletal_mesh().get_path_name()) if c.get_skeletal_mesh() else None
    try:
        d["retarget_root"] = str(c.get_retarget_root())
    except Exception as e:
        d["retarget_root_err"] = str(e)[:120]
    try:
        d["root_motion_bone"] = str(c.get_root_motion_bone())
    except Exception as e:
        d["root_motion_bone_err"] = str(e)[:120]
    chains = []
    try:
        for ch in c.get_retarget_chains():
            name = str(ch.chain_name)
            try:
                sb = str(c.get_retarget_chain_start_bone(name))
            except Exception as e:
                sb = "ERR " + str(e)[:60]
            try:
                eb = str(c.get_retarget_chain_end_bone(name))
            except Exception as e:
                eb = "ERR " + str(e)[:60]
            chains.append({"name": name, "start": sb, "end": eb})
    except Exception as e:
        d["chains_err"] = str(e)[:150]
    d["chains"] = chains
    return d

RIGS = [
    "/Game/Characters/Mannequins/Rigs/IK_Mannequin.IK_Mannequin",
    "/Game/Characters/Mannequin_UE4/Rigs/IK_UE4_Mannequin.IK_UE4_Mannequin",
    "/Game/Characters/NPR/iva/IK_iva_Mannequin.IK_iva_Mannequin",
]
OUT["rigs"] = [rig_info(p) for p in RIGS]

# Retargeter 的链映射 + 根设置
for rp in ("/Game/Characters/NPR/iva/RTG_iva.RTG_iva", "/Game/Characters/NPR/iva/RTG_UE4_iva.RTG_UE4_iva"):
    d = {"path": rp}
    a = unreal.load_asset(rp)
    try:
        c = unreal.IKRetargeterController.get_controller(a)
        d["num_ops"] = c.get_num_retarget_ops()
        try:
            d["root_settings"] = str(c.get_root_settings())[:400]
        except Exception as e:
            d["root_settings_err"] = str(e)[:120]
        maps = []
        for i in range(d["num_ops"]):
            try:
                name = str(c.get_op_name(i))
                try:
                    src = str(c.get_source_chain(name))
                except Exception:
                    src = "n/a"
                maps.append({"op": name, "source_chain": src})
            except Exception as e:
                maps.append({"op_idx": i, "err": str(e)[:80]})
        d["ops"] = maps
    except Exception as e:
        d["err"] = str(e)[:200]
    OUT.setdefault("retargeters", []).append(d)

with open(os.path.join(_PROJECT_ROOT, "Saved", "MV", "Log", "20261105", "_probe_root_chain.txt"), "w", encoding="utf-8") as f:
    f.write(json.dumps(OUT, ensure_ascii=False, indent=2))

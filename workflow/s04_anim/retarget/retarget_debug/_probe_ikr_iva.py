# -*- coding: utf-8 -*-
import os, unreal, json

OUT = {}
def gp(o, *names):
    for n in names:
        try:
            return o.get_editor_property(n)
        except Exception:
            pass
    return None

def dump_chains(ikrig):
    res = []
    for attr in ("retarget_chains", "chains", "retarget_definition"):
        try:
            val = ikrig.get_editor_property(attr)
        except Exception:
            continue
        if val is None:
            continue
        if attr == "retarget_definition":
            for sub in ("retarget_chains", "bone_chains", "chains"):
                try:
                    val = val.get_editor_property(sub)
                    break
                except Exception:
                    pass
        try:
            items = list(val)
        except Exception:
            continue
        for c in items:
            name = gp(c, "chain_name", "name")
            start = gp(c, "start_bone", "start_bone_name")
            end = gp(c, "end_bone", "end_bone_name")
            res.append({"name": str(name), "start": str(start), "end": str(end)})
        if res:
            break
    return res

def probe_rtg(path):
    r = {"path": path}
    a = unreal.load_asset(path)
    if not a:
        r["error"] = "asset not found"
        return r
    r["class"] = a.get_class().get_name()
    src = gp(a, "source_ik_rig", "source_ik_rig_asset", "source_ikrig")
    tgt = gp(a, "target_ik_rig", "target_ik_rig_asset", "target_ikrig")
    r["source_rig"] = str(src.get_path_name()) if src else None
    r["target_rig"] = str(tgt.get_path_name()) if tgt else None
    if src:
        try:
            r["source_chains"] = dump_chains(src)
        except Exception as e:
            r["source_chains_err"] = str(e)
    if tgt:
        try:
            r["target_chains"] = dump_chains(tgt)
        except Exception as e:
            r["target_chains_err"] = str(e)
    return r

OUT["rtg"] = [
    probe_rtg("/Game/Characters/NPR/iva/RTG_iva.RTG_iva"),
    probe_rtg("/Game/Characters/NPR/iva/RTG_UE4_iva.RTG_UE4_iva"),
]

# 目标骨架 root 附近的骨骼名
skel = unreal.load_asset("/Game/Characters/NPR/iva/SKEL_iva.SKEL_iva")
if skel:
    try:
        pose = skel.get_reference_pose() if hasattr(skel, "get_reference_pose") else None
        names = list(pose.get_bone_names()) if pose else []
        OUT["skel_iva_bone_count"] = len(names)
        OUT["skel_iva_first_12"] = [str(n) for n in names[:12]]
        OUT["skel_iva_root_like"] = [str(n) for n in names if any(k in str(n).lower() for k in ("root", "pelvis", "hips", "center", "centre"))][:20]
    except Exception as e:
        OUT["skel_err"] = str(e)

with open(os.path.join(os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                   "..", "..", "..", "..", "..", "..")),
                       "Saved", "MV", "Log", "20261105", "_probe_ikr_iva.txt"), "w", encoding="utf-8") as f:
    f.write(json.dumps(OUT, ensure_ascii=False, indent=2))

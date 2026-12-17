# -*- coding: utf-8 -*-
"""从真实 .blend 采集模型注册表证据（只读，不保存任何源文件）。
输出 JSON 到 OUT，供 model_registry.json 单一事实源核对。
用法: blender -b --factory-startup --python collect_model_registry.py -- <out.json>
"""
import bpy, json, os, sys

_MV = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # Scripts/MV
_ROOT = os.path.dirname(os.path.dirname(_MV))                                      # 工程根
ROOT = os.path.join(_ROOT, "MV", "pro", "lib", "char")                           # <工程>/MV/pro/lib/char
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
if _MV not in sys.path:
    sys.path.insert(0, _MV)
import mv_log
OUT = argv[0] if argv else mv_log.report_path("model_registry_raw.json")

# 候选：各角色目录的 *_MV*.blend + 原始模型；排除 _rigcheck 与显式中间版本
SKIP_TOKENS = ("_retarget_v", "_retarget_proto", "_pilot", "_paragon", "_autoweight",
               "_reweighted", "_arp_", "_fixed", "_candidate", "_old", "-待整理",
               "_meta_")
# 注册表明确消费的成品必须采集（不能被 SKIP_TOKENS 误过滤）
FORCE_INCLUDE = ("WuWa/WuWa_MV_dance.blend",)
# 部件骨架（头发/服装/饰品）不能当角色本体：顶点多但骨数少、不含完整人形链
PART_ARM = ("hair", "skirt", "shirt", "vest", "boot", "glove", "eyelash",
            "tear", "glasses", "necklace", "bra", "attachment", "liquid")

def eligible(rel):
    low = rel.lower().replace("\\", "/")
    if low.startswith("_rigcheck/"): return False
    if not low.endswith(".blend"): return False
    if any(low.endswith(t.lower()) for t in FORCE_INCLUDE): return True
    if any(t in low for t in SKIP_TOKENS): return False
    return True

files = []
for dirpath, _, names in os.walk(ROOT):
    for n in names:
        fp = os.path.join(dirpath, n)
        rel = os.path.relpath(fp, ROOT)
        if eligible(rel): files.append((rel, fp))
files.sort()
print("COLLECT_FILES", len(files), flush=True)

SOURCE_ARMS = ("SourMiku_Rigging",)

def collect(fp):
    bpy.ops.wm.open_mainfile(filepath=fp)
    arms = [o for o in bpy.data.objects if o.type == "ARMATURE"]
    meshes = [o for o in bpy.data.objects if o.type == "MESH" and len(o.data.vertices) > 0]
    votes = {}
    for m in meshes:
        nv = len(m.data.vertices)
        for md in m.modifiers:
            if md.type == "ARMATURE" and md.object is not None:
                votes[md.object.name] = votes.get(md.object.name, 0) + nv
    arm_out = []
    for a in arms:
        is_src = a.name in SOURCE_ARMS or a.name.startswith("SourMiku_Rigging")
        arm_out.append({
            "object": a.name, "armature_data": a.data.name,
            "bones": len(a.data.bones),
            "deform": sum(1 for b in a.data.bones if b.use_deform),
            "skinned_verts": votes.get(a.name, 0),
            "is_source_rig": is_src,
            "scale": [round(x, 4) for x in a.scale],
            "bone_names": [b.name for b in a.data.bones],
        })
    acts = []
    for a in bpy.data.actions:
        fc = [f for L in a.layers for st in L.strips
              for cb in getattr(st, "channelbags", []) for f in cb.fcurves]
        xs = [kp.co.x for f in fc for kp in f.keyframe_points]
        acts.append({"name": a.name, "fcurves": len(fc),
                     "frame_range": [round(min(xs), 1), round(max(xs), 1)] if xs else None})
    # 角色本体骨架：排除源骨架 + 部件骨架后，按「骨数优先、顶点数其次」。
    # 不能只按顶点数：多部件模型里头发/服装网格顶点更多会盖过人体骨架
    # （末世少女实证：Du Hair.005 25 骨/194101 顶点 > 人体 170 骨/146022 顶点）。
    for a in arm_out:
        a["is_part_rig"] = any(t in a["object"].lower() for t in PART_ARM)
    pool = [a for a in arm_out
            if not a["is_source_rig"] and not a["is_part_rig"]]
    if not pool:
        pool = [a for a in arm_out if not a["is_source_rig"]]
    primary = max(pool, key=lambda x: (x["bones"], x["skinned_verts"]))["object"] if pool else None
    # 多骨架且候选骨数差距小 → 选择不可靠，显式标低置信度供门禁判 UNKNOWN
    low_conf = False
    if len(pool) >= 2:
        ranked = sorted(pool, key=lambda x: (x["bones"], x["skinned_verts"]), reverse=True)
        if ranked[1]["bones"] >= ranked[0]["bones"] * 0.5:
            low_conf = True
    return {
        "file": fp, "exists": True,
        "armatures": arm_out,
        "meshes": len(meshes),
        "mesh_verts_total": sum(len(m.data.vertices) for m in meshes),
        "actions": acts,
        "fps": bpy.context.scene.render.fps,
        "frame_range": [bpy.context.scene.frame_start, bpy.context.scene.frame_end],
        "primary_armature": primary,
        "primary_low_confidence": low_conf,
    }

out = {"schema": "model_registry_raw/v1", "root": ROOT, "models": {}}
for rel, fp in files:
    try:
        rec = collect(fp)
        rec["rel"] = rel
        out["models"][rel] = rec
        print("OK", rel, "arms=", [a["object"] for a in rec["armatures"]],
              "primary=", rec["primary_armature"], flush=True)
    except Exception as e:
        out["models"][rel] = {"rel": rel, "file": fp, "exists": True,
                              "error": "%s: %s" % (type(e).__name__, e)}
        print("ERR", rel, repr(e), flush=True)

os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=2)
print("WROTE", OUT, "models=", len(out["models"]), flush=True)

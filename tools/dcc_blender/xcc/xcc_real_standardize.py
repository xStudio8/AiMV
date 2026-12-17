"""Real-model standardisation stage (Blender 5.x, headless).

Analyses an external MMD FBX against XCC's reference skeleton, generates a
bone-map proposal, splits the mesh into XCC wardrobe slots by material region,
remaps vertex groups to XCC bone names and exports slot FBXes.

IMPORTANT: this produces STRUCTURALLY valid assets, not final skin weights.
MMD auxiliary/physics bones inherit their nearest mapped ancestor's target, so
hair / skirt bones follow `head` / `pelvis`. Proper retargeting and weight
painting remain manual DCC work. The report states this explicitly.

Run:
  blender -b --python xcc_real_standardize.py -- --config <poc_config.json>
"""

import argparse
import json
import os
import pathlib
import re
import sys

import bpy
import bmesh

FBX_UE_READY = False  # Real_Out 结构标准化 PoC，未接线 UE 导入，禁止直接进 UE

for _p in (
    os.environ.get("XCC_PIPELINE_ROOT", ""),
    str(pathlib.Path(__file__).resolve().parent) if "__file__" in globals() else "",
):
    if _p and pathlib.Path(_p).is_dir() and _p not in sys.path:
        sys.path.insert(0, _p)
import xcc_paths  # noqa: E402


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--config", required=True)
    p.add_argument("--reference", default=None)
    p.add_argument("--source", default=None)
    p.add_argument("--out", default=None)
    p.add_argument("--max-slots", type=int, default=6)
    return p.parse_args(argv)


ARGS = parse_args()
CFG = xcc_paths.load_config(ARGS.config)
REF = pathlib.Path(CFG["reference_dir"])
OUT = pathlib.Path(ARGS.out or CFG["real_out_dir"])
OUT.mkdir(parents=True, exist_ok=True)
SOURCE = pathlib.Path(ARGS.source or CFG["source_fbx"])
REFERENCE = pathlib.Path(ARGS.reference or (REF / CFG["reference_assets"][0]["fbx"]))

# Exact MMD core names seen in the Fritia FBX (plus legacy 左/右 prefix forms).
CORE_MAP = {
    "センター": "pelvis", "グルーブ": "pelvis", "腰": "pelvis", "下半身": "pelvis",
    "上半身": "spine_02", "上半身2": "spine_04", "首": "neck_01", "頭": "head",
    "操作中心": "pelvis", "全ての親": "pelvis",
    "左肩": "clavicle_l", "右肩": "clavicle_r",
    "左腕": "upperarm_l", "右腕": "upperarm_r",
    "左ひじ": "lowerarm_l", "右ひじ": "lowerarm_r",
    "左手首": "hand_l", "右手首": "hand_r",
    "左足": "thigh_l", "右足": "thigh_r",
    "左ひざ": "calf_l", "右ひざ": "calf_r",
    "左足首": "foot_l", "右足首": "foot_r",
}

# MMD exports often use `腕.R` / `ひじ.L` style names.
SIDE_RULES = [
    (r"^肩(?:P|C)?\.([RL])", "clavicle_{s}"),
    (r"^腕捩.*\.([RL])", "upperarm_{s}"),
    (r"^腕\.([RL])", "upperarm_{s}"),
    (r"^ひじ.*\.([RL])", "lowerarm_{s}"),
    (r"^手捩.*\.([RL])", "lowerarm_{s}"),
    (r"^手首\.([RL])", "hand_{s}"),
    (r"^足\.([RL])", "thigh_{s}"),
    (r"^ひざ\.([RL])", "calf_{s}"),
    (r"^足首\.([RL])", "foot_{s}"),
    (r"^つま先\.([RL])", "ball_{s}"),
]

REPORT = {"errors": [], "parts": [], "source": {}, "mapping": {}}


def enable_fbx():
    try:
        bpy.ops.preferences.addon_enable(module="io_scene_fbx")
    except Exception:
        pass
    if not hasattr(bpy.ops.import_scene, "fbx"):
        raise RuntimeError("Blender FBX importer unavailable")


def direct_target(name, xcc_names):
    target = CORE_MAP.get(name)
    if not target:
        for pattern, template in SIDE_RULES:
            m = re.match(pattern, name)
            if m:
                target = template.format(s=m.group(1).lower())
                break
    if not target:
        if name.startswith("上半身2"):
            target = "spine_04"
        elif name.startswith("上半身"):
            target = "spine_02"
        elif name.startswith("下半身"):
            target = "pelvis"
        elif name.startswith("首"):
            target = "neck_01"
        elif name.startswith("頭"):
            target = "head"
    return target if target and target in xcc_names else None


def import_both():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    enable_fbx()
    bpy.ops.import_scene.fbx(filepath=str(SOURCE))
    src_arms = [o for o in bpy.data.objects if o.type == "ARMATURE"]
    src_meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    if not src_meshes:
        raise RuntimeError("source FBX has no mesh")
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=str(REFERENCE))
    new_objs = [o for o in bpy.data.objects if o not in before]
    xcc_arms = [o for o in new_objs if o.type == "ARMATURE"]
    if not xcc_arms:
        raise RuntimeError("reference FBX has no armature")
    return src_arms, src_meshes, xcc_arms[0]


def analyze(src_arms, src_meshes):
    mesh = max(src_meshes, key=lambda o: len(o.data.polygons))
    bones = [
        {"name": b.name, "parent": b.parent.name if b.parent else ""}
        for a in src_arms for b in a.data.bones
    ]
    materials = []
    for index, mat in enumerate(mesh.data.materials):
        faces = sum(1 for p in mesh.data.polygons if p.material_index == index)
        materials.append({
            "index": index,
            "name": mat.name if mat else "(none)",
            "polygons": faces,
        })
    shapes = sorted(
        k.name for k in mesh.data.shape_keys.key_blocks
    ) if mesh.data.shape_keys else []
    info = {
        "source_fbx": str(SOURCE),
        "mesh": mesh.name,
        "vertices": len(mesh.data.vertices),
        "polygons": len(mesh.data.polygons),
        "bone_count": len(bones),
        "materials": materials,
        "morphs": shapes,
    }
    REPORT["source"] = info
    (OUT / "source_assets.json").write_text(
        json.dumps({"bones": bones, **info}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return mesh, bones


def build_bone_map(src_bones, xcc_arm):
    xcc_names = {b.name for b in xcc_arm.data.bones}
    parent_of = {b["name"]: b["parent"] for b in src_bones}
    direct, effective, kinds = {}, {}, {}
    for entry in src_bones:
        name = entry["name"]
        hit = direct_target(name, xcc_names)
        if hit:
            direct[name] = hit
            effective[name] = hit
            kinds[name] = "direct"
            continue
        ancestor, found, current = "", None, parent_of.get(name, "")
        for _ in range(32):
            if not current:
                break
            candidate = direct_target(current, xcc_names)
            if candidate:
                found, ancestor = candidate, current
                break
            current = parent_of.get(current, "")
        if found:
            effective[name] = found
            kinds[name] = "inherited:" + ancestor
        else:
            effective[name] = "pelvis"
            kinds[name] = "default"
    stats = {
        "direct": sum(1 for k in kinds.values() if k == "direct"),
        "inherited": sum(1 for k in kinds.values() if k.startswith("inherited")),
        "default": sum(1 for k in kinds.values() if k == "default"),
        "source_bones": len(src_bones),
        "target_bones": len(xcc_names),
        "direct_coverage": round(len(direct) / max(1, len(src_bones)), 4),
    }
    data = {
        "schema": "xcc-bone-map/v1",
        "target_skeleton": CFG["ue_skeleton"],
        "direct_mapping": direct,
        "effective_mapping": effective,
        "mapping_kinds": kinds,
        "stats": stats,
        "note": "inherited = MMD auxiliary/physics bone folded to its nearest mapped ancestor; manual retargeting still required.",
    }
    (OUT / "bone_map.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    REPORT["mapping"] = stats
    return effective, xcc_names, stats


def slot_materials(materials):
    result = {}
    for slot, words in CFG["slot_map"].items():
        hits = [
            m["index"] for m in materials
            if m["polygons"] > 0
            and any(w.lower() in m["name"].lower() for w in words)
        ]
        if hits:
            result[slot] = hits
    return dict(list(result.items())[:ARGS.max_slots])


def make_part(mesh, xcc_arm, effective_map, xcc_names, slot, mat_indices):
    obj = mesh.copy()
    obj.data = mesh.data.copy()
    obj.name = "SK_Real_%s" % slot
    obj.data.name = obj.name + "_Mesh"
    bpy.context.collection.objects.link(obj)

    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.faces.ensure_lookup_table()
    delete = [f for f in bm.faces if f.material_index not in mat_indices]
    if len(delete) < len(bm.faces) - 5:
        bmesh.ops.delete(bm, geom=delete, context="FACES")
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()

    # Collapse all MMD vertex groups onto XCC bone names (accumulate duplicates).
    idx_to_target = {
        vg.index: effective_map.get(vg.name, "pelvis")
        for vg in obj.vertex_groups
    }
    accum = {}
    for v in obj.data.vertices:
        per = {}
        for g in v.groups:
            target = idx_to_target.get(g.group, "pelvis")
            per[target] = per.get(target, 0.0) + g.weight
        for target, weight in per.items():
            accum[(target, v.index)] = accum.get((target, v.index), 0.0) + weight
    for vg in list(obj.vertex_groups):
        obj.vertex_groups.remove(vg)
    created = {}
    for (target, vertex_index), weight in accum.items():
        group = created.get(target)
        if group is None:
            group = obj.vertex_groups.new(name=target)
            created[target] = group
        group.add([vertex_index], min(1.0, weight), "REPLACE")

    for mod in list(obj.modifiers):
        if mod.type == "ARMATURE":
            obj.modifiers.remove(mod)
    mod = obj.modifiers.new(name="XCC_Armature", type="ARMATURE")
    mod.object = xcc_arm
    obj.parent = xcc_arm
    return obj, list(created.keys())


def export_part(obj, xcc_arm, path):
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    xcc_arm.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.export_scene.fbx(
        filepath=str(path), use_selection=True,
        object_types={"MESH", "ARMATURE"},
        add_leaf_bones=False, bake_space_transform=False,
        use_mesh_modifiers=True, mesh_smooth_type="FACE", path_mode="AUTO",
    )
    return path.exists(), path.stat().st_size if path.exists() else 0


def main():
    try:
        src_arms, src_meshes, xcc_arm = import_both()
        mesh, src_bones = analyze(src_arms, src_meshes)
        effective_map, xcc_names, _stats = build_bone_map(src_bones, xcc_arm)
        slots = slot_materials(REPORT["source"]["materials"])
        rows = []
        for slot, mat_indices in slots.items():
            obj, groups = make_part(
                mesh, xcc_arm, effective_map, xcc_names, slot, mat_indices
            )
            fbx_name = "SK_Real_%s.fbx" % slot
            ok, size = export_part(obj, xcc_arm, OUT / fbx_name)
            REPORT["parts"].append({
                "slot": slot,
                "row_name": "Real_%s_A" % slot,
                "asset_name": "SK_Real_%s" % slot,
                "material_indices": mat_indices,
                "polygons": len(obj.data.polygons),
                "xcc_vertex_groups": groups,
                "group_count": len(groups),
                "exported": ok,
                "bytes": size,
            })
            rows.append({
                "row_name": "Real_%s_A" % slot,
                "slot": slot,
                "template_row": "F4_Hair" if slot == "Hair" else "F4_Torso",
                "asset_name": "SK_Real_%s" % slot,
                "display_name": "Real %s A" % slot,
                "fbx": str(OUT / fbx_name),
            })
            bpy.data.objects.remove(obj, do_unlink=True)
        manifest = {
            "schema": "xcc-poc/v1",
            "profile": "real",
            "engine": CFG["engine"],
            "skeleton": CFG["ue_skeleton"],
            "import_dest": "/Game/XANDRA/Imported/Real",
            "wardrobe_dir": CFG["wardrobe_dir"],
            "template_table": CFG["template_table"],
            "poc_table": "DT_Real_Modern",
            "rows": rows,
            "warning": "Structural standardisation only; skin weights need manual retargeting.",
        }
        (OUT / "xcc_export_manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    except Exception as exc:
        REPORT["errors"].append(repr(exc))

    (OUT / "real_parts_report.json").write_text(
        json.dumps(REPORT, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("XCC_REAL_DONE %s" % json.dumps({
        "parts": [(p["slot"], p["polygons"], p["group_count"], p["bytes"])
                  for p in REPORT["parts"]],
        "mapping": REPORT.get("mapping"),
        "errors": REPORT["errors"],
    }, ensure_ascii=False))


main()

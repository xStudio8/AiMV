"""PoC step 2 (Blender 5.x, headless).

Takes the XCC reference FBX (shared skeleton), produces two slot FBXes and an
exchange manifest, and inventories an external MMD model for the next stage.

Run:
  blender -b --python xcc_step2_blender.py -- --config <poc_config.json>
           [--skip-fritia]
"""

import argparse
import json
import os
import pathlib
import sys

import bpy
import bmesh

# UE FBX 契约单一事实源：优先当前布局 MV/workflow，兼容历史 Assets/mv/workflow
_p = os.path.dirname(os.path.abspath(__file__))
for _ in range(8):
    _q = os.path.join(_p, "MV", "workflow")
    if not os.path.isfile(os.path.join(_q, "fbx_contract.py")):
        _q = os.path.join(_p, "Assets", "mv", "workflow")
    if os.path.isfile(os.path.join(_q, "fbx_contract.py")):
        sys.path.insert(0, _q)
        break
    _p = os.path.dirname(_p)
import fbx_contract  # noqa: E402
FBX_UE_READY = True   # SK_PoC_*.fbx 由 xcc_step3_import.py 导入 UE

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
    p.add_argument("--skip-fritia", action="store_true")
    return p.parse_args(argv)


ARGS = parse_args()
CFG = xcc_paths.load_config(ARGS.config)
REF = pathlib.Path(CFG["reference_dir"])
OUT = pathlib.Path(CFG["exchange_dir"])
OUT.mkdir(parents=True, exist_ok=True)
REPORT = {"errors": [], "parts": [], "reference_bones": 0}


def enable_fbx():
    try:
        bpy.ops.preferences.addon_enable(module="io_scene_fbx")
    except Exception:
        pass
    if not hasattr(bpy.ops.import_scene, "fbx"):
        raise RuntimeError("Blender FBX importer unavailable")


def clean_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    enable_fbx()


def load_reference():
    fbx = REF / CFG["reference_assets"][0]["fbx"]
    if not fbx.exists():
        raise FileNotFoundError("run step 1 first: %s" % fbx)
    clean_scene()
    bpy.ops.import_scene.fbx(filepath=str(fbx))
    arms = [o for o in bpy.data.objects if o.type == "ARMATURE"]
    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    if not arms or not meshes:
        raise RuntimeError("reference FBX has no armature/mesh: %s / %s" % (arms, meshes))
    arm = arms[0]
    src = max(meshes, key=lambda o: len(o.data.polygons))
    bones = [b.name for b in arm.data.bones]
    REPORT["reference_bones"] = len(bones)
    (OUT / "reference_bones.json").write_text(
        json.dumps({"skeleton": CFG["ue_skeleton"], "count": len(bones),
                    "bones": bones}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return arm, src


def make_part(src, arm, row, index):
    """Duplicate the reference mesh and keep a distinct polygon subset."""
    obj = src.copy()
    obj.data = src.data.copy()
    obj.name = row["asset_name"]
    obj.data.name = row["asset_name"] + "_Mesh"
    bpy.context.collection.objects.link(obj)
    for mod in obj.modifiers:
        if mod.type == "ARMATURE":
            mod.object = arm
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.faces.ensure_lookup_table()
    faces = list(bm.faces)
    mat_count = len(obj.data.materials)
    if mat_count > 1:
        delete = [f for f in faces if f.material_index != index]
    else:
        delete = faces[::2] if index == 0 else faces[1::2]
    if len(delete) < len(faces) - 10:
        bmesh.ops.delete(bm, geom=delete, context="FACES")
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    return obj


def export_part(obj, arm, fbx_path):
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    arm.select_set(True)
    bpy.context.view_layer.objects.active = obj
    kw = fbx_contract.apply(dict(
        filepath=str(fbx_path),
        use_selection=True,
        object_types={"MESH", "ARMATURE"},
        path_mode="AUTO",
    ))
    bpy.ops.export_scene.fbx(**kw)
    return fbx_path.exists(), fbx_path.stat().st_size if fbx_path.exists() else 0


def inventory_fritia():
    src = pathlib.Path(CFG["source_fbx"])
    if not src.exists():
        REPORT["fritia"] = {"error": "source fbx not found"}
        return
    try:
        clean_scene()
        bpy.ops.import_scene.fbx(filepath=str(src))
        meshes = [o for o in bpy.data.objects if o.type == "MESH"]
        arms = [o for o in bpy.data.objects if o.type == "ARMATURE"]
        materials = sorted({m.name for o in meshes for m in o.data.materials if m})
        shape_keys = sorted({
            k.name for o in meshes
            if o.data.shape_keys for k in o.data.shape_keys.key_blocks
        })
        bones = sorted({b.name for a in arms for b in a.data.bones})
        slot_hits = {}
        for slot, words in CFG["slot_map"].items():
            slot_hits[slot] = [
                m for m in materials
                if any(w.lower() in m.lower() for w in words)
            ][:6]
        REPORT["fritia"] = {
            "fbx": str(src),
            "mesh_objects": len(meshes),
            "armature_bones": len(bones),
            "material_count": len(materials),
            "materials": materials[:40],
            "morph_count": len(shape_keys),
            "morphs": shape_keys[:40],
            "slot_candidates": slot_hits,
            "note": "inventory only; this model is not retargeted in the PoC",
        }
    except Exception as exc:
        REPORT["fritia"] = {"error": str(exc)}


def main():
    try:
        arm, src = load_reference()
        for index, row in enumerate(CFG["rows"]):
            obj = make_part(src, arm, row, index)
            fbx = OUT / row["fbx"]
            ok, size = export_part(obj, arm, fbx)
            REPORT["parts"].append({
                "asset_name": row["asset_name"],
                "slot": row["slot"],
                "fbx": str(fbx),
                "exported": ok,
                "bytes": size,
                "polygons": len(obj.data.polygons),
            })
            bpy.data.objects.remove(obj, do_unlink=True)
    except Exception as exc:
        REPORT["errors"].append("reference stage: %r" % (exc,))

    if not ARGS.skip_fritia:
        inventory_fritia()

    manifest = {
        "schema": "xcc-poc/v1",
        "engine": CFG["engine"],
        "skeleton": CFG["ue_skeleton"],
        "import_dest": CFG["import_dest"],
        "wardrobe_dir": CFG["wardrobe_dir"],
        "template_table": CFG["template_table"],
        "poc_table": CFG["poc_table"],
        "rows": [
            {
                "row_name": r["row_name"],
                "slot": r["slot"],
                "template_row": r["template_row"],
                "asset_name": r["asset_name"],
                "display_name": r["display_name"],
                "fbx": str(OUT / r["fbx"]),
            }
            for r in CFG["rows"]
        ],
    }
    (OUT / "xcc_export_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (OUT / "blender_poc_report.json").write_text(
        json.dumps(REPORT, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    # DONE marker 不在这里打印：必须等下面的显式判定通过，否则
    # run_poc.ps1 只看 marker 会把导出失败当作成功继续跑 step3。


main()
# 导出失败不得静默成功：否则 PoC_Out 残留旧 FBX，step3 用 replace_existing
# 重新导入旧产物并再次得到 skeleton_ok=true（假 PASS）。
if (REPORT.get("errors") or not REPORT.get("parts")
        or any(not p.get("exported") for p in REPORT["parts"])):
    print("XCC_STEP2_FAIL %s" % json.dumps(
        {"errors": REPORT["errors"],
         "parts": [(p.get("asset_name"), p.get("exported"))
                   for p in REPORT["parts"]]}, ensure_ascii=False))
    sys.exit(1)
print("XCC_STEP2_DONE %s" % json.dumps({
    "parts": [(p["asset_name"], p["bytes"]) for p in REPORT["parts"]],
    "bones": REPORT["reference_bones"],
    "errors": REPORT["errors"],
}, ensure_ascii=False))

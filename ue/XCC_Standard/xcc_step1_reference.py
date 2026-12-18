"""PoC step 1 (UE Editor Python).

Exports XCC's shared-skeleton reference meshes to FBX for Blender, and dumps
DT_Standard as JSON so the importer can build new rows from real field names.

Run: UnrealEditor-Cmd.exe XCC.uproject -run=pythonscript -script=<this file> -unattended -nop4
"""

import json
import os
import pathlib
import sys
import traceback

import unreal

for _p in (
    os.environ.get("XCC_PIPELINE_ROOT", ""),
    str(pathlib.Path(__file__).resolve().parent) if "__file__" in globals() else "",
    str(pathlib.Path(unreal.Paths.project_dir()) / "Scripts/MV/ue/XCC_Standard"),
):
    if _p and pathlib.Path(_p).is_dir() and _p not in sys.path:
        sys.path.insert(0, _p)
import xcc_paths  # noqa: E402

CFG = xcc_paths.load_config()
REF = pathlib.Path(CFG["reference_dir"])
OUT = pathlib.Path(CFG["exchange_dir"])
REF.mkdir(parents=True, exist_ok=True)
OUT.mkdir(parents=True, exist_ok=True)

report = {"exports": [], "errors": []}


def export_asset(asset_path, fbx_path):
    asset = unreal.EditorAssetLibrary.load_asset(asset_path)
    if asset is None:
        raise RuntimeError("asset not found: %s" % asset_path)
    task = unreal.AssetExportTask()
    task.set_editor_property("object", asset)
    task.set_editor_property("filename", str(fbx_path))
    task.set_editor_property("automated", True)
    task.set_editor_property("replace_identical", True)
    ok = unreal.Exporter.run_asset_export_task(task)
    return {
        "asset": asset_path,
        "fbx": str(fbx_path),
        "run_export_task": bool(ok),
        "exists": fbx_path.exists(),
        "bytes": fbx_path.stat().st_size if fbx_path.exists() else 0,
    }


import time

for _asset_path in [CFG["ue_skeleton"]] + [i["asset"] for i in CFG["reference_assets"]]:
    unreal.EditorAssetLibrary.load_asset(_asset_path)
time.sleep(3)

try:
    report["exports"].append(
        export_asset(CFG["ue_skeleton"], REF / "XCC_Skeleton_Reference.fbx")
    )
except Exception:
    report["errors"].append(traceback.format_exc())

for item in CFG["reference_assets"]:
    try:
        report["exports"].append(
            export_asset(item["asset"], REF / item["fbx"])
        )
    except Exception:
        report["errors"].append(traceback.format_exc())

schema_path = OUT / "DT_Standard_template.json"
try:
    table = unreal.EditorAssetLibrary.load_asset(
        "%s/%s" % (CFG["wardrobe_dir"], CFG["template_table"])
    )
    if table is None:
        raise RuntimeError("DT_Standard not found")
    report["table_export_ok"] = bool(
        unreal.DataTableFunctionLibrary.export_data_table_to_json_file(
            table, str(schema_path)
        )
    )
    rows = json.loads(schema_path.read_text(encoding="utf-8"))
    report["row_count"] = len(rows)
    report["row_keys"] = sorted(rows[0].keys()) if rows else []
    report["template_rows"] = [
        r for r in rows
        if r.get("Name") in ("F4_Hair", "F4_Torso")
    ][:2]
except Exception:
    report["errors"].append(traceback.format_exc())

(OUT / "contract_probe.json").write_text(
    json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
)
unreal.log("XCC_STEP1 %s" % json.dumps({
    "exports": [(e["fbx"].split("/")[-1], e["bytes"]) for e in report["exports"]],
    "table_rows": report.get("row_count"),
    "errors": len(report["errors"]),
}, ensure_ascii=False))
print("XCC_STEP1_DONE")

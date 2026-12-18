"""PoC validator (UE Editor Python).

Authoritative checks against loaded UObjects (no binary string guessing):
shared skeleton, RowName uniqueness, composite parent tables, and whether the
merged dynamic table really exposes the new rows to the creator UI.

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
OUT = pathlib.Path(CFG["exchange_dir"])
REPORT = pathlib.Path(CFG["report_path"]).parent / "validation_report.json"
DYNAMIC = (
    "/Game/XANDRA/CharacterCreator/Blueprints/XCCDynamicCache/"
    "DataTables/DT_MeshesDynamic"
)
CHECKS = []


def check(name, ok, detail=""):
    CHECKS.append({"name": name, "ok": bool(ok), "detail": str(detail)})


def path_of(obj):
    return obj.get_path_name() if hasattr(obj, "get_path_name") else str(obj)


def main():
    skel = unreal.EditorAssetLibrary.load_asset(CFG["ue_skeleton"])
    skel_path = path_of(skel) if skel else ""
    check("xcc_skeleton_loaded", skel is not None, skel_path)

    for row in CFG["rows"]:
        asset = row["asset_name"]
        mesh = unreal.EditorAssetLibrary.load_asset(
            "%s/%s.%s" % (CFG["import_dest"], asset, asset)
        )
        if mesh is None:
            check("asset_%s" % asset, False, "missing")
            continue
        actual = mesh.get_editor_property("skeleton")
        check("skeleton_%s" % asset, path_of(actual) == skel_path, path_of(actual))
        check(
            "morphs_%s" % asset,
            len(mesh.get_all_morph_target_names() or []) > 0,
            "%d morphs" % len(mesh.get_all_morph_target_names() or []),
        )

    table_path = "%s/%s" % (CFG["wardrobe_dir"], CFG["poc_table"])
    table = unreal.EditorAssetLibrary.load_asset(table_path)
    check("poc_table_exists", table is not None, table_path)
    if table:
        tmp = OUT / "validation_table.json"
        unreal.DataTableFunctionLibrary.export_data_table_to_json_file(table, str(tmp))
        rows = json.loads(tmp.read_text(encoding="utf-8"))
        names = [r.get("Name") for r in rows]
        check("row_names_unique", len(names) == len(set(names)), len(names))
        for row in CFG["rows"]:
            target = next(
                (r for r in rows if r.get("Name") == row["row_name"]), None
            )
            ok = bool(
                target and row["asset_name"] in str(target.get("Mesh", ""))
                and target.get("Mesh Wardrobe Type") == row["slot"]
            )
            check("row_%s" % row["row_name"], ok, json.dumps(target or {}, ensure_ascii=False)[:200])

    dynamic = unreal.EditorAssetLibrary.load_asset(DYNAMIC)
    check("dynamic_table_loaded", dynamic is not None, DYNAMIC)
    if dynamic:
        parents = [path_of(p) for p in dynamic.get_editor_property("parent_tables")]
        check(
            "poc_table_is_parent",
            any(CFG["poc_table"] in p for p in parents),
            "%d parents" % len(parents),
        )
        try:
            merged = [str(n) for n in unreal.DataTableFunctionLibrary.get_data_table_row_names(dynamic)]
        except Exception as exc:
            merged = []
            check("merged_rows_api", False, str(exc))
        for row in CFG["rows"]:
            check(
                "ui_row_%s" % row["row_name"],
                any(row["row_name"] in n for n in merged),
                "%d merged rows" % len(merged),
            )

    result = {
        "checks": CHECKS,
        "passed": sum(1 for c in CHECKS if c["ok"]),
        "failed": sum(1 for c in CHECKS if not c["ok"]),
        "errors": [],
    }
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    unreal.log("XCC_VALIDATE %s" % json.dumps({
        "passed": result["passed"], "failed": result["failed"],
    }))
    print("XCC_VALIDATE_DONE")


try:
    main()
except Exception:
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps({
        "checks": CHECKS, "errors": [traceback.format_exc()],
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print("XCC_VALIDATE_DONE")

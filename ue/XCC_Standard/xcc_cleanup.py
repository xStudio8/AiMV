"""PoC rollback (UE Editor Python).

Default: dry-run, only reports what would be removed.
Set environment variable XCC_CLEANUP_CONFIRM=1 to actually delete assets.

Removes: composite table parent reference, DT_PoC_Modern, and the two PoC
SkeletalMeshes. FBX/JSON files under Scripts/MV/ue/XCC_Standard are left untouched.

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
REPORT = pathlib.Path(CFG["report_path"]).parent / "cleanup_report.json"
DYNAMIC = (
    "/Game/XANDRA/CharacterCreator/Blueprints/XCCDynamicCache/"
    "DataTables/DT_MeshesDynamic"
)
CONFIRM = os.environ.get("XCC_CLEANUP_CONFIRM", "") == "1"

# verdict=UNKNOWN 表示「无法确认」：默认 dry-run 只生成计划，不能算验证通过。
# executed=True 才是真的删过资产；编排层 run_poc.ps1 据此判定。
actions = {"confirm": CONFIRM, "removed": [], "planned": [], "errors": [],
           "executed": False, "verdict": "UNKNOWN"}


def record(path):
    actions["planned"].append(path)
    if CONFIRM:
        ok = bool(unreal.EditorAssetLibrary.delete_asset(path))
        actions["removed"].append({"path": path, "ok": ok})
        if not ok:
            actions["errors"].append("删除失败: %s" % path)


def main():
    dynamic = unreal.EditorAssetLibrary.load_asset(DYNAMIC)
    if dynamic:
        parents = list(dynamic.get_editor_property("parent_tables") or [])
        kept = [
            p for p in parents
            if CFG["poc_table"] not in (
                p.get_path_name() if hasattr(p, "get_path_name") else str(p)
            )
        ]
        if len(kept) != len(parents):
            actions["planned"].append(DYNAMIC + " (remove 1 parent reference)")
            if CONFIRM:
                dynamic.set_editor_property("parent_tables", kept)
                saved = unreal.EditorAssetLibrary.save_loaded_asset(dynamic)
                if saved is None:
                    actions["errors"].append("save_unknown: %s" % DYNAMIC)
                actions["removed"].append({"path": DYNAMIC, "ok": bool(saved)})

    record("%s/%s" % (CFG["wardrobe_dir"], CFG["poc_table"]))
    for row in CFG["rows"]:
        asset = row["asset_name"]
        record("%s/%s.%s" % (CFG["import_dest"], asset, asset))

    try:
        clear = getattr(
            getattr(unreal, "CPP_XCharFileUtils", None),
            "clear_queued_code_errors", None,
        )
        if callable(clear) and CONFIRM:
            clear()
    except Exception:
        pass

    if CONFIRM:
        actions["executed"] = True
        removed_ok = sum(1 for r in actions["removed"] if r.get("ok"))
        if not actions["planned"] or removed_ok < len(actions["planned"]):
            actions["errors"].append(
                "仅 %d/%d 项删除确认成功" % (removed_ok, len(actions["planned"])))
        actions["verdict"] = "FAIL" if actions["errors"] else "PASS"
    else:
        # DRY-RUN 不写 errors（不是脚本失败），但 verdict 必须保持 UNKNOWN，
        # 让编排层按「无法确认一律 FAIL」处理，而不是打印「cleanup 无 errors」。
        actions["verdict"] = "UNKNOWN"
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(
        json.dumps(actions, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    unreal.log("XCC_CLEANUP %s" % json.dumps({
        "confirm": CONFIRM, "planned": len(actions["planned"]),
        "executed": actions["executed"], "verdict": actions["verdict"],
        "errors": len(actions["errors"]),
    }))
    if actions["verdict"] != "PASS":
        print("XCC_CLEANUP_NOT_DONE verdict=%s" % actions["verdict"])
    else:
        print("XCC_CLEANUP_DONE")


try:
    main()
except Exception:
    actions["errors"].append(traceback.format_exc())
    actions["verdict"] = "FAIL"
    actions["executed"] = False
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(
        json.dumps(actions, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("XCC_CLEANUP_NOT_DONE verdict=FAIL")

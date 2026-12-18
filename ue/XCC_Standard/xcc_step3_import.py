"""PoC step 3 (UE Editor Python).

Imports the Blender FBXes onto XCC's shared skeleton and registers their rows
in a new wardrobe DataTable by cloning real DT_Standard rows.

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
MANIFEST = json.loads(
    (OUT / "xcc_export_manifest.json").read_text(encoding="utf-8")
)
REPORT = {
    "imports": [],
    "rows": [],
    "errors": [],
    "needs_editor_restart": True,
}

skel_obj = unreal.EditorAssetLibrary.load_asset(CFG["ue_skeleton"])
if skel_obj is None:
    raise RuntimeError("XCC skeleton not found: %s" % CFG["ue_skeleton"])
SKEL_PATH = skel_obj.get_path_name()


def import_one(row):
    task = unreal.AssetImportTask()
    task.set_editor_property("filename", row["fbx"])
    task.set_editor_property("destination_path", CFG["import_dest"])
    task.set_editor_property("destination_name", row["asset_name"])
    task.set_editor_property("automated", True)
    task.set_editor_property("save", True)
    task.set_editor_property("replace_existing", True)

    opt = unreal.FbxImportUI()
    opt.set_editor_property("import_mesh", True)
    opt.set_editor_property("import_as_skeletal", True)
    opt.set_editor_property("import_materials", False)
    opt.set_editor_property("import_textures", False)
    opt.set_editor_property("import_animations", False)
    opt.set_editor_property("skeleton", skel_obj)
    try:
        skel_data = opt.get_editor_property("skeletal_mesh_import_data")
        if skel_data:
            skel_data.set_editor_property("import_morph_targets", True)
    except Exception:
        REPORT["errors"].append("import_morph_targets: " + traceback.format_exc())
    task.set_editor_property("options", opt)
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    return [str(p) for p in task.get_editor_property("imported_object_paths")]


for row in MANIFEST["rows"]:
    info = {"row_name": row["row_name"], "asset_name": row["asset_name"]}
    try:
        info["imported_paths"] = import_one(row)
        mesh = unreal.EditorAssetLibrary.load_asset(
            "%s/%s.%s" % (CFG["import_dest"], row["asset_name"], row["asset_name"])
        )
        if mesh:
            actual = mesh.get_editor_property("skeleton")
            info["skeleton"] = actual.get_path_name() if actual else ""
            info["skeleton_ok"] = info["skeleton"] == SKEL_PATH
            info["morph_count"] = len(mesh.get_all_morph_target_names() or [])
        else:
            info["error"] = "mesh not found after import"
    except Exception:
        info["error"] = traceback.format_exc()
    REPORT["imports"].append(info)

try:
    wardrobe = CFG["wardrobe_dir"]
    table_path = "%s/%s" % (wardrobe, CFG["poc_table"])
    if not unreal.EditorAssetLibrary.does_asset_exist(table_path):
        src = "%s/%s" % (wardrobe, CFG["template_table"])
        REPORT["table_created_from"] = src
        unreal.EditorAssetLibrary.duplicate_asset(src, table_path)
    table = unreal.EditorAssetLibrary.load_asset(table_path)
    if table is None:
        raise RuntimeError("PoC table missing: %s" % table_path)

    current_path = OUT / "DT_PoC_current.json"
    unreal.DataTableFunctionLibrary.export_data_table_to_json_file(
        table, str(current_path)
    )
    rows = json.loads(current_path.read_text(encoding="utf-8"))
    by_name = {r["Name"]: r for r in rows}
    for row in MANIFEST["rows"]:
        template = by_name.get(row["template_row"])
        if template is None:
            raise RuntimeError("template row not found: %s" % row["template_row"])
        new = dict(template)
        asset = row["asset_name"]
        new["Name"] = row["row_name"]
        new["Mesh"] = "/Script/Engine.SkeletalMesh'%s/%s.%s'" % (
            CFG["import_dest"], asset, asset
        )
        new["Display Name"] = row["display_name"]
        new["Notes"] = "PoC generated from %s by xcc_step3_import.py" % row["template_row"]
        by_name[row["row_name"]] = new
        REPORT["rows"].append({
            "name": row["row_name"],
            "slot": new.get("Mesh Wardrobe Type"),
            "mesh": new["Mesh"],
        })

    merged = OUT / "DT_PoC_merged.json"
    merged.write_text(
        json.dumps(list(by_name.values()), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    REPORT["fill_ok"] = bool(
        unreal.DataTableFunctionLibrary.fill_data_table_from_json_file(
            table, str(merged)
        )
    )
    REPORT["row_count"] = len(list(by_name.values()))
    # 消费返回值：fill 成功但 save 失败时，PoC DataTable 并没有真正落盘。
    # 保留原始返回值：bool(None) 会把「UE 未给出可确认结果」压成 False，
    # 与下面的 save_unknown 判定自相矛盾。
    REPORT["table_saved"] = unreal.EditorAssetLibrary.save_loaded_asset(table)
except Exception:
    REPORT["errors"].append(traceback.format_exc())

# Rebuild the dynamic composite tables. OnStart is the official entry point but
# its plugin-relative asset lookup can fail in a commandlet, so fall back to
# registering the new table as a CompositeDataTable parent directly.
DYNAMIC = (
    "/Game/XANDRA/CharacterCreator/Blueprints/XCCDynamicCache/"
    "DataTables/DT_MeshesDynamic"
)
try:
    xcc = getattr(unreal, "CPP_XCharFileUtils", None)
    on_start = getattr(xcc, "on_start", None) if xcc else None
    if callable(on_start):
        on_start()
        REPORT["on_start_called"] = True
    else:
        REPORT["on_start_called"] = False
except Exception:
    REPORT["errors"].append("on_start: " + traceback.format_exc())

try:
    dynamic = unreal.EditorAssetLibrary.load_asset(DYNAMIC)
    if dynamic:
        parents = list(dynamic.get_editor_property("parent_tables") or [])
        paths = [
            p.get_path_name() if hasattr(p, "get_path_name") else str(p)
            for p in parents
        ]
        REPORT["dynamic_parents"] = paths
        if not any(CFG["poc_table"] in p for p in paths):
            new_parent = unreal.EditorAssetLibrary.load_asset(
                "%s/%s" % (CFG["wardrobe_dir"], CFG["poc_table"])
            )
            if new_parent is None:
                raise RuntimeError("PoC table asset missing")
            parents.append(new_parent)
            dynamic.set_editor_property("parent_tables", parents)
            REPORT["dynamic_table_saved"] = unreal.EditorAssetLibrary.save_loaded_asset(dynamic)
            REPORT["dynamic_table_updated"] = True
        else:
            REPORT["dynamic_table_updated"] = False
        REPORT["dynamic_parents_after"] = [
            p.get_path_name() if hasattr(p, "get_path_name") else str(p)
            for p in dynamic.get_editor_property("parent_tables")
        ]
        REPORT["dynamic_table_loaded"] = True
    else:
        REPORT["dynamic_table_loaded"] = False
        REPORT["errors"].append("dynamic table: 资产未加载 %s" % DYNAMIC)
except Exception:
    REPORT["errors"].append("dynamic table: " + traceback.format_exc())

try:
    clear = getattr(getattr(unreal, "CPP_XCharFileUtils", None),
                    "clear_queued_code_errors", None)
    if callable(clear):
        clear()
except Exception:
    pass

# 关键成功条件必须显式判定，并把结论写进报告供编排层消费。
# 旧版只看日志/DONE，残留的旧 FBX 用 replace_existing 重导也会形成假成功。
# REPORT["errors"] 只作告警（on_start / dynamic table 是 commandlet 容错项）。
imports = REPORT.get("imports", [])
# imported_paths 为空说明本次根本没导入资产，load_asset 命中的是上一次
# 残留的旧 mesh（skeleton_ok 仍可能为 True）——正是要消灭的假 PASS。
bad = [i.get("row_name") for i in imports
       if not i.get("skeleton_ok") or not i.get("imported_paths")]
# save_loaded_asset 的三种结果分开处理：
#   False       = 明确保存失败 -> FAIL；
#   None        = UE 没给出可确认结果 -> save_unknown，由编排层拒绝；
#   字段缺失     = 主 try 中途抛异常（例如 fill 之后 save 抛错）-> 同样 FAIL，
#                 不能因为 fill_ok 已为 True 就把整段洗成 PASS。
table_saved = REPORT.get("table_saved", "MISSING")
save_bad = []
if table_saved is False or table_saved == "MISSING":
    save_bad.append("table_saved")
if REPORT.get("dynamic_table_saved") is False:
    save_bad.append("dynamic_table_saved")
REPORT["save_unknown"] = [k for k in ("table_saved", "dynamic_table_saved")
                          if k in REPORT and REPORT[k] is None]
if not imports or bad or not REPORT.get("fill_ok") or save_bad:
    REPORT["verdict"] = "FAIL"
    REPORT["fatal"] = ("imports=%d bad_skeleton=%s fill_ok=%s save_bad=%s"
                       % (len(imports), bad, REPORT.get("fill_ok"), save_bad))
else:
    REPORT["verdict"] = "PASS"

report_path = pathlib.Path(CFG["report_path"])
report_path.parent.mkdir(parents=True, exist_ok=True)
report_path.write_text(
    json.dumps(REPORT, ensure_ascii=False, indent=2), encoding="utf-8"
)
unreal.log("XCC_STEP3 %s" % json.dumps({
    "verdict": REPORT["verdict"],
    "imports": [(i["row_name"], i.get("skeleton_ok"), i.get("morph_count"))
                for i in REPORT["imports"]],
    "rows": len(REPORT["rows"]),
    "fill_ok": REPORT.get("fill_ok"),
    "errors": len(REPORT["errors"]),
}, ensure_ascii=False))
if REPORT["verdict"] != "PASS":
    raise RuntimeError("XCC step3 校验未通过: %s" % REPORT["fatal"])
print("XCC_STEP3_DONE")

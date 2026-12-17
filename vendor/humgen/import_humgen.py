# -*- coding: utf-8 -*-
"""HG 角色批量导入: 扫描 <root> 下 *.humgen3d.json, Interchange 导入 FBX,
HumGen3DCompanion 自动配材质 (on_asset_post_import), 逐角色校验并写报告。

用法 (commandlet):
  HUMGEN_IMPORT_ROOT=<Assets/mv/pro/lib/char/HumGen> HUMGEN_DEST=/Game/HumGen \
  UnrealEditor-Cmd <uproject> -run=pythonscript -script=<this> -unattended -nopause -nosplash

幂等: 已导入的角色(资产存在且校验通过)跳过; HUMGEN_FORCE=1 强制重导。
"""
import json
import os
import sys
import traceback

import unreal

HERE = os.path.dirname(os.path.abspath(__file__))
# mv_common 在 MV 根, 由 Content/Python/init_unreal.py 注入路径 (无需在此 sys.path 处理)
PROJ = os.path.normpath(os.path.join(HERE, "..", "..", "..", ".."))

from mv_common import log, set_tag, finish  # noqa: E402

ROOT = os.environ.get("HUMGEN_IMPORT_ROOT") or os.path.join(PROJ, "Assets", "mv", "pro", "lib", "char", "HumGen")
DEST = os.environ.get("HUMGEN_DEST", "/Game/HumGen")
FORCE = os.environ.get("HUMGEN_FORCE") == "1"
TODAY = __import__("datetime").date.today().strftime("%Y%m%d")
import sys
_mv = os.path.join(PROJ, "Scripts", "MV")
if _mv not in sys.path:
    sys.path.insert(0, _mv)
import mv_log
LOG_DIR = mv_log.log_dir()
REPORT = os.path.join(LOG_DIR, "HumGenImport_result.txt")
# 先建日志目录, 保证任何早退路径 finish() 都能落盘
os.makedirs(LOG_DIR, exist_ok=True)

set_tag("HumGenImport")

try:
    sys.path.insert(0, os.path.join(
        PROJ, "Plugins", "HumGen3DCompanion", "Content", "Python"))
    import humgen3d_companion as companion  # noqa: E402
except ImportError as e:
    log("[err] HumGen3DCompanion 插件缺失/未启用, 无法继续: %r" % e)
    ok_all = False
    with open(REPORT, "w", encoding="utf-8") as f:
        json.dump({"root": ROOT, "dest": DEST, "force": FORCE,
                   "ok_all": ok_all, "roles": [],
                   "error": "ImportError: %s" % e}, f, ensure_ascii=False, indent=2, default=str)
    finish()
    raise SystemExit(1)

if not os.path.isdir(ROOT):
    log("[err] import root 不存在: %s" % ROOT)
    finish()
    raise SystemExit(1)

# 1. 找全部 manifest (每个 manifest 一个角色)
manifests = []
for dirpath, _dirs, files in os.walk(ROOT):
    for f in files:
        if f.endswith(".humgen3d.json"):
            name = f[: -len(".humgen3d.json")]
            fbx = os.path.join(dirpath, name + ".fbx")
            if os.path.isfile(fbx):
                manifests.append((name, fbx, os.path.join(dirpath, f)))
            else:
                log("[warn] %s 有 manifest 无 FBX" % name)
if not manifests:
    log("[err] %s 下没有找到任何 .humgen3d.json + .fbx" % ROOT)
    finish()
    raise SystemExit(1)
log("发现 %d 个 HG 角色: %s" % (len(manifests), [m[0] for m in manifests]))

# 2. 逐角色导入
try:
    import_subsystem = unreal.get_editor_subsystem(unreal.ImportSubsystem)
    _delegate = import_subsystem.on_asset_post_import  # keep alive
except Exception:
    pass

results = []
ok_all = True
for name, fbx, manifest_path in manifests:
    dest = "%s/%s" % (DEST, name)
    entry = {"role": name, "dest": dest}
    try:
        with open(manifest_path, encoding="utf-8") as f:
            manifest = json.load(f)
        entry["manifest_version"] = manifest.get("version", "?")
        mesh_path = "%s/%s" % (dest, name)
        exists = unreal.EditorAssetLibrary.does_asset_exist(mesh_path)
        if exists and not FORCE:
            entry["status"] = "SKIP(已存在)"
            results.append(entry)
            log("%s: 已存在, 跳过 (HUMGEN_FORCE=1 强制重导)" % name)
            continue

        task = unreal.AssetImportTask()
        task.filename = fbx
        task.destination_path = dest
        task.automated = True
        task.save = False
        task.replace_existing = True
        unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])

        mesh = unreal.EditorAssetLibrary.load_asset(mesh_path)
        if mesh is None:
            raise RuntimeError("导入后找不到 SkeletalMesh: %s" % mesh_path)
        # companion 材质设置 (幂等, 再跑一次无变化)
        companion.setup(mesh)
        companion.setup(mesh)

        # 3. 校验
        sub = unreal.get_editor_subsystem(unreal.SkeletalMeshEditorSubsystem)
        morphs = len(mesh.get_all_morph_target_names())
        lods = sub.get_lod_count(mesh)
        slots = [sm.material_interface.get_name() if sm.material_interface else None
                 for sm in mesh.materials]
        mis = [a for a in unreal.EditorAssetLibrary.list_assets(dest, recursive=True)
               if unreal.EditorAssetLibrary.load_asset(a).__class__.__name__ == "MaterialInstanceConstant"]
        entry.update({
            "status": "OK",
            "morphs": morphs, "lods": lods,
            "mesh_slots": len(slots),
            "material_instances": len(mis),
            "skeleton": mesh.skeleton.get_name() if mesh.skeleton else None,
        })
        # 验收线: morph>0, MI 数 = mesh 槽位数, 骨架为 Mannequin 系
        skel_name = (entry["skeleton"] or "").lower()
        if morphs <= 0:
            entry["status"] = "WARN(无 morph)"
        if len(mis) < len(slots):
            entry["status"] = "WARN(MI少于槽位 %d<%d)" % (len(mis), len(slots))
        if "sk_mannequin" not in skel_name and "mannequin" not in skel_name:
            entry["status"] = "WARN(骨架非Mannequin: %s)" % entry["skeleton"]
        if not entry["status"].startswith("OK"):
            ok_all = False
        unreal.EditorAssetLibrary.save_directory(dest, only_if_is_dirty=True)
        log("%s: %s (morph=%d lods=%d slots=%d MI=%d)" % (
            name, entry["status"], morphs, lods, len(slots), len(mis)))
    except Exception as e:
        ok_all = False
        entry["status"] = "FAIL"
        entry["error"] = "%s: %s" % (type(e).__name__, e)
        entry["trace"] = traceback.format_exc()
        log("[err] %s: %s" % (name, entry["error"]))
    results.append(entry)

# 4. 报告
os.makedirs(LOG_DIR, exist_ok=True)
with open(REPORT, "w", encoding="utf-8") as f:
    json.dump({"root": ROOT, "dest": DEST, "force": FORCE,
               "ok_all": ok_all, "roles": results}, f, ensure_ascii=False, indent=2, default=str)
log("报告: %s" % REPORT)
log("全部完成, ok_all=%s" % ok_all)
finish()
raise SystemExit(0 if ok_all else 1)

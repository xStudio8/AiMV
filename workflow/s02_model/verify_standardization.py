# -*- coding: utf-8 -*-
"""多模型验证「二、Blender 标准化工作流」是否真的能处理异构模型（无头、只读）。

一次 Blender 进程内循环多个模型，覆盖 MMD PMX 路线与非 MMD（Rigify / HG / 游戏提取）路线：
  1. 清空场景 -> mmd_tools 导入 PMX（或直接只读打开 .blend）
  2. 采集骨架 / 主网格 / shape keys / 材质槽 / 单位 / 尺度 / 骨名体系等指标
  3. PMX 路线额外用 --dry-run 真实走一遍 export_mmd_from_blender.py 的
     find_roots / find_parts / resolve_action / write_manifest 主流程
  4. 按 PASS / WARN / FAIL / INFO 分级，落 v3 结构化 JSON（含 verdict）供 doctor 逐项重算
  5. 内置自检 8 例（6 负例 + 2 正例）+ 内容指纹 + 时间戳 + 覆盖标记 + 原子写：
     保证「验证器自己还有效」可被独立复算，而不是只信自报的 PASS 摘要
     PMX 无论好坏都显式写 fbx_has_mesh；dry-run 失败不得声称已证明有网格

只读保证：不写 FBX、不写 ue_import_manifest.json、不保存任何 .blend；
--dry-run 的 outdir 指向 log/<日期>/std_verify_outdir/，不碰源素材目录。
报告: Saved/MV/Log/<YYYYMMDD>/standardization_verify.json

用法:
  blender.exe -b --python verify_standardization.py -- [--limit N] [--no-blends]
              [--pmx <相对路径> ...] [--blend <相对路径> ...] [--out <json>]
"""
import argparse
import contextlib
import hashlib
import io
import json
import os
import runpy
import sys
import time
import traceback

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
SETUP = os.path.dirname(os.path.dirname(HERE))     # Scripts/MV
TOOLS = os.path.dirname(SETUP)                      # Tools
ROOT = os.path.dirname(TOOLS)                       # 工程根
if SETUP not in sys.path:
    sys.path.insert(0, SETUP)
import mv_log
LOG_DIR = mv_log.log_dir()
EXPORT_SCRIPT = os.path.join(SETUP, "workflow", "s02_model", "adapters", "mmd",
                             "export_mmd_from_blender.py")

SCHEMA_VERSION = 3   # v3: PMX 必须显式写 fbx_has_mesh；报告带 verdict/退出结论
GENERATOR = "Scripts/MV/workflow/s02_model/verify_standardization.py"
MIN_UNIQUE_SOURCES = 4
MIN_PMX_MODELS = 4

# 2026-11-20: MMD 源已从 Assets/mmd 迁至 pro/lib/char/mmd；
# 异构样本库 MMD-模型-舞蹈 已迁出工程，采样口径收紧为 4 个主模型。
_LIB = os.path.join("Assets", "mv", "pro", "lib", "char", "mmd")
DEFAULT_PMX = (
    os.path.join(_LIB, "pmx", "Fritia", "Fritia.pmx"),
    os.path.join(_LIB, "pmx", "iva", "iva.pmx"),
    os.path.join(_LIB, "pmx", "LanRuo", "lanruo_Apose.pmx"),
    os.path.join(_LIB, "pmx", "LanYing", "LanYing.pmx"),
)
DEFAULT_BLEND = (
    os.path.join("Assets", "mv", "pro", "lib", "char", "HumGen", "HG_Asian_F_Abby.blend"),
    os.path.join("Assets", "mv", "pro", "lib", "char", "SourMiku", "SourMiku.blend"),
    os.path.join("Assets", "mv", "pro", "lib", "char", "Nikki", "Nikki_2.0.blend"),
    os.path.join("Assets", "mv", "pro", "lib", "char", "WuWa", "CHISA1.blend"),
)

# 与 blender_workflow.py 的 STD_EXPORT_KWARGS 保持一致（独立白名单，不 import 导出脚本）
FBX_KWARGS = (
    "apply_unit_scale=True",
    'apply_scale_options="FBX_SCALE_NONE"',
    "add_leaf_bones=False",
    "use_mesh_modifiers=False",
    "bake_anim_use_all_bones=True",
    "use_custom_props=False",
)


def cli_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--no-blends", action="store_true")
    ap.add_argument("--no-pmx", action="store_true")
    ap.add_argument("--no-synthetic", action="store_true")
    ap.add_argument("--pmx", action="append", default=[])
    ap.add_argument("--blend", action="append", default=[])
    ap.add_argument("--out", default="")
    return ap.parse_args(argv)


def rel(path):
    return os.path.join(ROOT, path) if not os.path.isabs(path) else path


def clear_scene():
    """不 read_factory_settings（会重置 preferences 导致 mmd_tools 被禁用）。"""
    for o in list(bpy.data.objects):
        try:
            bpy.data.objects.remove(o, do_unlink=True)
        except Exception:
            pass


def bone_name_style(arm):
    names = [b.name for b in list(arm.data.bones)[:40]]
    non_ascii = sum(1 for n in names if any(ord(c) > 127 for c in n))
    ue = sum(1 for n in names
             if n.lower().startswith(("pelvis", "spine_", "thigh_", "calf_"))
             or n.endswith(("_l", "_r")))
    if non_ascii > len(names) * 0.3:
        return "mmd_original"
    if ue > len(names) * 0.3:
        return "ue_naming"
    return "other"


def collect(kind, path):
    """采集标准化链路真正依赖的结构指标。"""
    objs = list(bpy.data.objects)
    roots = [o for o in objs if getattr(o, "mmd_type", None) == "ROOT"]
    arms = [o for o in objs if o.type == "ARMATURE"]
    meshes = [o for o in objs
              if o.type == "MESH" and len(o.data.vertices) > 0]
    shaped = [m for m in meshes if getattr(m.data, "shape_keys", None)]
    arm = max(arms, key=lambda o: len(o.data.bones), default=None)
    # 修复后的 find_parts: 优先带 shape_keys 的最大网格, 否则回退最大网格
    mesh = max(shaped or meshes, key=lambda o: len(o.data.vertices), default=None)

    sk_count = len(mesh.data.shape_keys.key_blocks) - 1 if (
        mesh and mesh.data.shape_keys) else 0
    drivers = 0
    if mesh and mesh.data.shape_keys and mesh.data.shape_keys.animation_data:
        drivers = len(mesh.data.shape_keys.animation_data.drivers)
    mats = len(mesh.data.materials) if mesh else 0
    empty_slots = sum(1 for m in mesh.data.materials if m is None) if mesh else 0

    height = None
    if mesh:
        from mathutils import Vector
        zs = [(mesh.matrix_world @ Vector(c)).z for c in mesh.bound_box]
        height = round(max(zs) - min(zs), 3)

    scene = bpy.context.scene
    return {
        "kind": kind,
        "path": os.path.relpath(path, ROOT),
        "name": os.path.splitext(os.path.basename(path))[0],
        "mmd_roots": [o.name for o in roots],
        "armature_count": len(arms),
        "bone_count": len(arm.data.bones) if arm else 0,
        "bone_name_style": bone_name_style(arm) if arm else None,
        "mesh_count": len(meshes),
        "mesh_with_shape_keys": len(shaped),
        "mesh_selected": mesh.name if mesh else None,
        "legacy_find_parts_mesh": bool(shaped),   # 旧逻辑只会选带 shape_keys 的
        "shape_key_count": sk_count,
        "morph_driver_count": drivers,
        "material_slots": mats,
        "empty_material_slots": empty_slots,
        "height_bu": height,
        "unit_system": scene.unit_settings.system,
        "scale_length": round(float(scene.unit_settings.scale_length), 4),
        "fps": round(scene.render.fps / scene.render.fps_base, 2),
    }


def grade(metrics):
    """按标准化契约判级；异构模型只记录差异，不因「不是 MMD」判 FAIL。"""
    checks = {}
    is_pmx = metrics["kind"] == "pmx"
    checks["armature_present"] = "PASS" if metrics["bone_count"] > 0 else "FAIL"
    checks["mesh_for_fbx"] = "PASS" if metrics["mesh_selected"] else "FAIL"
    checks["material_slots"] = "PASS" if metrics["material_slots"] > 0 else "FAIL"
    if is_pmx:
        checks["mmd_root"] = "PASS" if metrics["mmd_roots"] else "FAIL"
        checks["bone_naming"] = ("PASS" if metrics["bone_name_style"] == "mmd_original"
                                 else "WARN")
    else:
        checks["route"] = "INFO"   # 非 MMD 路线走 CC5/Rigify，不走 MMD 导出
    if not metrics["legacy_find_parts_mesh"] and metrics["mesh_selected"]:
        checks["no_shape_key_fallback"] = "WARN"
    if not metrics["shape_key_count"]:
        checks["shape_keys"] = "INFO"
    if metrics["empty_material_slots"]:
        checks["empty_material_slots"] = "WARN"
    return checks


def fbx_mesh_from_log(text):
    """从 dry-run 日志判定 FBX 是否含主网格（抽成纯函数以便负例自检覆盖）。

    日志形如 `model X | armature=A | mesh=B`；mesh=None 表示只会导出骨架。
    同时校验日志里确实出现过 model 行，避免「日志被截断/没跑到主流程」被当成通过。
    """
    if "model " not in text or " | armature=" not in text:
        return "FAIL"          # 没跑到 find_roots/find_parts 主流程，不能算验证过
    return "FAIL" if "mesh=None" in text else "PASS"


def negative_controls():
    """内置负例自检：证明本验证器仍然抓得住坏模型，而不是恒返回 PASS。

    每次实跑都随报告落盘；doctor 会重算并要求全部通过。这是「验证功能本身
    是否正常」的自证，避免验证器退化成假 PASS 但没人发现。
    """
    good = {
        "kind": "pmx", "bone_count": 399, "mesh_selected": "Body",
        "material_slots": 31, "mmd_roots": ["Fritia"],
        "bone_name_style": "mmd_original", "legacy_find_parts_mesh": True,
        "shape_key_count": 30, "empty_material_slots": 0,
    }
    cases = []

    def add(name, metrics, expected, log_text=None):
        if log_text is not None:
            actual = "FAIL" if fbx_mesh_from_log(log_text) == "FAIL" else "PASS"
        else:
            actual = "FAIL" if "FAIL" in grade(metrics).values() else "PASS"
        cases.append({"name": name, "expected": expected,
                      "actual": actual, "ok": actual == expected})

    add("healthy_model_is_pass", good, "PASS")
    add("no_armature_is_fail", dict(good, bone_count=0), "FAIL")
    add("no_mesh_is_fail", dict(good, mesh_selected=None), "FAIL")
    add("no_material_is_fail", dict(good, material_slots=0), "FAIL")
    add("no_mmd_root_is_fail", dict(good, mmd_roots=[]), "FAIL")
    add("empty_fbx_log_is_fail", good, "FAIL", log_text="")
    add("mesh_none_log_is_fail", good, "FAIL",
        log_text="model X | armature=A | mesh=None")
    add("normal_log_is_pass", good, "PASS",
        log_text="model X | armature=A | mesh=Body")
    failed = sum(1 for c in cases if not c["ok"])
    return {"cases": cases, "passed": len(cases) - failed, "failed": failed}


def run_export_dryrun():
    """真实执行 export_mmd_from_blender.py 的 --dry-run 主流程。

    返回 (level, detail, mesh_none)：mesh_none=True 表示 FBX 会退化成只有骨架。
    """
    outdir = os.path.join(LOG_DIR, "std_verify_outdir")
    saved = sys.argv
    sys.argv = [EXPORT_SCRIPT, "--",
                "--outdir", outdir,
                "--dry-run", "--skip-pmx", "--skip-vmd",
                "--fbx-frame-end", "2", "--no-fix-textures"]
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            runpy.run_path(EXPORT_SCRIPT, run_name="__main__")
        text = buf.getvalue()
        return "PASS", "", (fbx_mesh_from_log(text) == "FAIL")
    except SystemExit as e:
        return "FAIL", "sys.exit(%s)" % e.code, False
    except Exception as e:
        return "FAIL", "%s: %s" % (type(e).__name__, e), False
    finally:
        sys.argv = saved


def enable_mmd_tools():
    """后台模式兜底：用户偏好里 mmd_tools 未生效时显式启用（幂等）。

    坑：bpy.ops.<分类>.<算子> 的属性访问不抛 AttributeError，只有真正
    调用时才报 "could not be found"——不能用属性访问探测算子是否已注册。
    这里无条件尝试启用两个候选名，是否成功交给 verify_pmx 的导入循环判定。
    """
    try:
        import addon_utils
        for cand in ("mmd_tools", "bl_ext.blender_org.mmd_tools"):
            try:
                addon_utils.enable(cand, default_set=True, persistent=True)
            except Exception:
                pass
    except Exception:
        pass
    return True


def verify_pmx(path):
    clear_scene()
    enable_mmd_tools()
    imported, import_ok, last_err = "", False, ""
    for op in ("import_model", "import_pmx"):
        try:
            getattr(bpy.ops.mmd_tools, op)(filepath=path)
            imported, import_ok = op, True
            break
        except (AttributeError, RuntimeError) as e:
            last_err = "%s: %r" % (op, e)
    if not import_ok:
        return {"kind": "pmx", "path": os.path.relpath(path, ROOT),
                "checks": {"import": "FAIL"}, "error": last_err}
    bpy.context.scene.frame_start = 1
    bpy.context.scene.frame_end = 2
    m = collect("pmx", path)
    m["import_operator"] = imported
    checks = grade(m)
    ok, detail, mesh_none = run_export_dryrun()
    checks["export_dryrun"] = ok
    # v3: 无论好坏都显式落盘；doctor 把缺键视为「没验证过」而判 FAIL
    # dry-run 本身失败时不能声称「已证明 FBX 有网格」
    checks["fbx_has_mesh"] = ("FAIL" if (mesh_none or ok != "PASS") else "PASS")
    m["export_dryrun_detail"] = detail
    m["checks"] = checks
    return m


def verify_no_shapekey_case(path):
    """合成变体：剥离全部 shape keys，验证 find_parts 回退是否让 FBX 仍有网格。

    修复前该场景 find_parts 返回 mesh=None -> FBX 只剩骨架（UE 空模型）；
    修复后应回退到顶点数最多的网格，dry-run 日志不再出现 mesh=None。
    纯内存操作，不保存 .blend。
    """
    clear_scene()
    try:
        bpy.ops.mmd_tools.import_model(filepath=path)
    except (AttributeError, RuntimeError):
        bpy.ops.mmd_tools.import_pmx(filepath=path)
    bpy.context.scene.frame_start = 1
    bpy.context.scene.frame_end = 2
    stripped = 0
    for o in bpy.data.objects:
        if o.type == "MESH" and getattr(o.data, "shape_keys", None):
            try:
                o.shape_key_clear()
                stripped += 1
            except Exception:
                pass
    m = collect("synthetic_no_shapekeys", path)
    m["name"] = m["name"] + " (shapekeys stripped)"
    m["stripped_meshes"] = stripped
    ok, detail, mesh_none = run_export_dryrun()
    legacy_mesh_none = not m["legacy_find_parts_mesh"]
    m["legacy_would_export_empty"] = legacy_mesh_none
    m["checks"] = {
        "shape_keys_removed": "PASS" if stripped else "FAIL",
        "export_dryrun": ok,
        "legacy_would_export_empty": "FAIL" if not legacy_mesh_none else "INFO",
        "fbx_has_mesh": "FAIL" if (mesh_none or ok != "PASS") else "PASS",
    }
    m["export_dryrun_detail"] = detail
    return m


def verify_blend(path):
    try:
        bpy.ops.wm.open_mainfile(filepath=path)
    except Exception as e:
        return {"kind": "blend", "path": os.path.relpath(path, ROOT),
                "checks": {"open": "FAIL"}, "error": repr(e)}
    m = collect("blend", path)
    m["checks"] = grade(m)
    return m


def check_fbx_contract():
    try:
        with open(EXPORT_SCRIPT, "r", encoding="utf-8") as f:
            src = f.read()
    except OSError as e:
        return {"level": "FAIL", "missing": [], "error": repr(e)}
    code = "\n".join(ln for ln in src.splitlines()
                     if not ln.lstrip().startswith("#"))
    missing = [k for k in FBX_KWARGS if k not in code]
    return {"level": "FAIL" if missing else "PASS", "missing": missing,
            "count": len(FBX_KWARGS)}


def main():
    a = cli_args()
    pmx = [rel(x) for x in (a.pmx or DEFAULT_PMX)] if not a.no_pmx else []
    blends = ([rel(x) for x in (a.blend or DEFAULT_BLEND)]
              if not a.no_blends else [])
    if a.limit:
        pmx, blends = pmx[:a.limit], blends[:a.limit]

    results = []
    for path in pmx:
        label = os.path.basename(path)
        if not os.path.isfile(path):
            results.append({"kind": "pmx", "path": os.path.relpath(path, ROOT),
                            "checks": {"source_exists": "FAIL"}})
            print("[STD] FAIL %s (source missing)" % label)
            continue
        try:
            r = verify_pmx(path)
        except Exception:
            r = {"kind": "pmx", "path": os.path.relpath(path, ROOT),
                 "checks": {"import": "FAIL"}, "error": traceback.format_exc()}
        results.append(r)
        vals = list(r["checks"].values())
        level = ("FAIL" if "FAIL" in vals else
                 "WARN" if "WARN" in vals else
                 "PASS" if "PASS" in vals else "INFO")
        print("[STD] %-4s %-28s bone=%s mesh=%s sk=%s mat=%s style=%s dryrun=%s" % (
            level, label, r.get("bone_count"), bool(r.get("mesh_selected")),
            r.get("shape_key_count"), r.get("material_slots"),
            r.get("bone_name_style"), r.get("checks", {}).get("export_dryrun")))
    if pmx and not a.no_synthetic:
        try:
            r = verify_no_shapekey_case(pmx[0])
            results.append(r)
            print("[STD] %-4s %-28s stripped=%s fbx_has_mesh=%s" % (
                "FAIL" if "FAIL" in r["checks"].values() else "PASS",
                "synthetic/no-shapekeys", r.get("stripped_meshes"),
                r["checks"].get("fbx_has_mesh")))
        except Exception:
            results.append({"kind": "synthetic_no_shapekeys",
                            "checks": {"run": "FAIL"},
                            "error": traceback.format_exc()})
    for path in blends:
        label = os.path.basename(path)
        if not os.path.isfile(path):
            results.append({"kind": "blend", "path": os.path.relpath(path, ROOT),
                            "checks": {"source_exists": "FAIL"}})
            continue
        try:
            r = verify_blend(path)
        except Exception:
            r = {"kind": "blend", "path": os.path.relpath(path, ROOT),
                 "checks": {"open": "FAIL"}, "error": traceback.format_exc()}
        results.append(r)
        print("[STD] %-28s bone=%s mesh=%s sk=%s mat=%s style=%s height=%s" % (
            label, r.get("bone_count"), bool(r.get("mesh_selected")),
            r.get("shape_key_count"), r.get("material_slots"),
            r.get("bone_name_style"), r.get("height_bu")))

    contract = check_fbx_contract()
    self_test = negative_controls()
    counts = {"PASS": 0, "WARN": 0, "FAIL": 0, "INFO": 0}
    unknown = set()
    for r in results:
        for lv in r.get("checks", {}).values():
            if lv in counts:
                counts[lv] += 1
            else:
                unknown.add(lv)
    if unknown:
        counts["FAIL"] += len(unknown)     # 未知等级不能静默丢弃
    if contract["level"] == "FAIL":
        counts["FAIL"] += 1
    else:
        counts["PASS"] += 1
    model_fails = sum(1 for r in results
                      if "FAIL" in r.get("checks", {}).values())
    full_coverage = (a.limit == 0 and not a.no_pmx and not a.no_blends
                     and not a.no_synthetic and not a.pmx and not a.blend
                     and not a.out)
    # v3: 把退出结论写进报告，doctor 会用重算的 counts 反向核对，
    # 避免「验证器自己 exit 1、报告却 run_complete=True」被误读为通过。
    failed = (counts["FAIL"] > 0 or self_test["failed"] > 0
              or contract["level"] == "FAIL" or unknown)
    report = {
        "schema_version": SCHEMA_VERSION,
        "generated": time.strftime("%Y-%m-%d %H:%M:%S"),
        "generated_epoch": time.time(),
        "run_complete": True,
        "blender": bpy.app.version_string,
        "generator": GENERATOR,
        "config": {
            "full_coverage": full_coverage,
            "limit": a.limit, "no_pmx": a.no_pmx, "no_blends": a.no_blends,
            "no_synthetic": a.no_synthetic, "custom_pmx": bool(a.pmx),
            "custom_blend": bool(a.blend), "custom_out": bool(a.out),
        },
        "model_count": len(results),
        "model_fails": model_fails,
        "verdict": "FAIL" if failed else "PASS",
        "counts": counts,
        "fbx_contract": contract,
        "self_test": self_test,
        "models": results,
    }
    # 内容指纹：doctor 会剔除本字段后重算，手改/截断报告即被拒
    payload = json.dumps(report, sort_keys=True, ensure_ascii=False)
    report["payload_sha256"] = hashlib.sha256(payload.encode("utf-8")).hexdigest()

    out = a.out or os.path.join(LOG_DIR, "standardization_verify.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    tmp = out + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    os.replace(tmp, out)      # 原子写，崩溃不会留下半截报告
    print("[STD] REPORT=%s verdict=%s" % (out, report["verdict"]))
    print("[STD] SUMMARY models=%d model_fails=%d counts=%s self_test=%d/%d full_coverage=%s" % (
        len(results), model_fails, counts, self_test["passed"],
        len(self_test["cases"]), full_coverage))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

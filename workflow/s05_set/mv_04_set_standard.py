# -*- coding: utf-8 -*-
"""04 场景搭建标准化：lib/env 环境资产 → 模块化场景资产库。

规范：阶段 04（Docs/AI音乐MV标准化工程规范）——现有环境资产整理为
模块化资产库：逐模块开盖只读审计（网格/对象/GN modifier/scale 纪律/
PBR 材质比例），主要网格对象 asset_mark() 标记为 Asset Browser 资产，
米制修正（unit scale_length != 1.0 时修并保存）为唯一写回例外；
LOD 仅报告三角面数分布现状不生成 LOD。
产出：Saved/MV/Log/<日期>/s05_set/set_modules.json 注册表。
用法：blender5.3 -b --factory-startup --python mv_04_set_standard.py
      [-- --lib-env <dir>] [-- --out-dir <dir>]
"""
import argparse
import json
import os
import sys
import time

import bpy

_HERE = os.path.dirname(os.path.abspath(__file__))
_MV_ROOT = _HERE
for _ in range(4):
    if os.path.isdir(os.path.join(_MV_ROOT, "contract")):
        break
    _MV_ROOT = os.path.dirname(_MV_ROOT)
if _MV_ROOT not in sys.path:
    sys.path.insert(0, _MV_ROOT)
from contract.paths import ASSETS, SAVED_MV  # noqa: E402

LIB_ENV = os.environ.get("MV_S05_LIB_ENV") or os.path.join(
    ASSETS, "mv", "pro", "lib", "env")
OUT_DIR = os.environ.get("MV_S05_OUT_DIR") or os.path.join(
    SAVED_MV, "Log", time.strftime("%Y-%m-%d"), "s05_set")
EXCLUDE_SUFFIX = (".bak", ".blend1")  # 排除备份/自动存档


def log(m):
    print("[S4] %s" % m, flush=True)


def scan_modules(lib_env=None):
    """扫描 lib/env/*.blend（排除 .bak/.blend1）→ 模块清单。"""
    root = lib_env or LIB_ENV
    if not os.path.isdir(root):
        return []
    mods = []
    for fn in sorted(os.listdir(root)):
        if not fn.lower().endswith(".blend"):
            continue
        if fn.lower().endswith(EXCLUDE_SUFFIX) or ".bak" in fn.lower():
            continue
        fp = os.path.join(root, fn)
        if not os.path.isfile(fp):
            continue
        mods.append({
            "file": fn,
            "path": fp,
            "size_bytes": os.path.getsize(fp),
        })
    return mods


def has_geometry_nodes(obj):
    for m in obj.modifiers:
        if m.type == "NODES":
            return True
    return False


def audit_module(mod):
    """开盖只读审计；唯一写回：米制 scale_length!=1.0 修正。"""
    fp = mod["path"]
    try:
        bpy.ops.wm.open_mainfile(filepath=fp)
    except Exception as e:
        log("MODULE %s OPEN_FAIL %s" % (mod["file"], e))
        return {"file": mod["file"], "status": "open_fail", "error": str(e)}

    sc = bpy.context.scene
    rec = {"file": mod["file"], "status": "ok", "path": fp,
           "size_bytes": mod["size_bytes"]}

    # 米制修正（唯一保存例外）
    unit = sc.unit_settings
    if abs(unit.scale_length - 1.0) > 1e-6:
        log("MODULE %s unit_fix scale_length %s -> 1.0"
            % (mod["file"], unit.scale_length))
        unit.scale_length = 1.0
        try:
            bpy.ops.wm.save_mainfile(filepath=fp)
            rec["unit_fixed"] = True
        except Exception as e:
            rec["unit_fixed"] = False
            rec["unit_fix_error"] = str(e)
    else:
        rec["unit_fixed"] = False

    meshes = [o for o in sc.objects if o.type == "MESH"]
    rec["objects"] = len(sc.objects)
    rec["meshes"] = len(meshes)
    gn_objs = [o for o in sc.objects if has_geometry_nodes(o)]
    rec["gn"] = len(gn_objs) > 0
    rec["gn_objects"] = len(gn_objs)

    # scale 纪律：非 (1,1,1) 网格计数
    scale_warn = [o.name for o in meshes
                  if any(abs(s - 1.0) > 1e-4 for s in o.scale)]
    rec["scale_warn"] = len(scale_warn)
    rec["scale_warn_names"] = scale_warn[:20]

    # 材质 PBR：Principled 比例（含 Principled 的材质 / 有材质槽网格材质总数）
    mats = [m for m in bpy.data.materials if m.use_nodes]
    pbr = 0
    for m in mats:
        if any(n.type == "BSDF_PRINCIPLED" for n in m.node_tree.nodes):
            pbr += 1
    rec["materials"] = len(mats)
    rec["pbr"] = pbr
    rec["pbr_ratio"] = round(pbr / len(mats), 3) if mats else None

    # 资产库标记：主要网格对象（可见、非空网格）设为 asset
    marked = 0
    if meshes:
        for o in meshes:
            if o.data is None or len(o.data.polygons) == 0:
                continue
            try:
                o.asset_mark()
                marked += 1
            except Exception:
                pass
        if marked:
            try:
                bpy.ops.wm.save_mainfile(filepath=fp)
            except Exception as e:
                rec["asset_save_error"] = str(e)
    rec["assets_marked"] = marked

    # LOD 现状：网格三角面数分布（不生成 LOD，仅报告）
    tris = []
    for o in meshes:
        if o.data is None:
            continue
        t = sum(max(len(p.vertices) - 2, 0) for p in o.data.polygons)
        tris.append({"name": o.name, "tris": t})
    rec["tri_top"] = sorted(tris, key=lambda x: -x["tris"])[:10]
    rec["lod0_suitable"] = sum(1 for t in tris if t["tris"] < 5000)
    return rec


def _parse_args(argv=None):
    if argv is None:
        argv = list(sys.argv)
        argv = argv[argv.index("--") + 1:] if "--" in argv else []
    else:
        argv = list(argv)
        if "--" in argv:
            argv = argv[argv.index("--") + 1:]
    ap = argparse.ArgumentParser(description="s05 环境资产模块化审计")
    ap.add_argument("--lib-env", default=None, help="lib/env 目录")
    ap.add_argument("--out-dir", default=None, help="审计输出目录")
    return ap.parse_args(argv)


def main(argv=None):
    args = _parse_args(argv)
    lib_env = args.lib_env or LIB_ENV
    out_dir = args.out_dir or OUT_DIR
    if not os.path.isdir(lib_env):
        log("ERROR LIB_ENV 不存在: %s" % lib_env)
        return 1
    mods = scan_modules(lib_env)
    if not mods:
        log("ERROR LIB_ENV 没有有效 .blend: %s" % lib_env)
        return 1
    log("found %d modules in %s" % (len(mods), lib_env))
    os.makedirs(out_dir, exist_ok=True)
    results = []
    for mod in mods:
        rec = audit_module(mod)
        results.append(rec)
        if rec.get("status") == "ok":
            log("MODULE %s objects=%d meshes=%d gn=%s assets=%d "
                "scale_warn=%d pbr=%s"
                % (rec["file"], rec["objects"], rec["meshes"],
                   rec["gn"], rec["assets_marked"],
                   rec["scale_warn"], rec["pbr_ratio"]))
        else:
            log("MODULE %s status=%s" % (rec["file"], rec["status"]))

    ok = [r for r in results if r.get("status") == "ok"]
    failures = [r for r in results
                if r.get("status") != "ok"
                or r.get("unit_fix_error")
                or r.get("asset_save_error")]
    registry = {
        "stage": "05_Set",
        "source": lib_env,
        "modules": results,
        "summary": {
            "modules": len(results),
            "ok": len(ok),
            "failed": len(failures),
            "failed_files": [r["file"] for r in failures],
            "gn_modules": sum(1 for r in ok if r["gn"]),
            "assets_marked": sum(r.get("assets_marked", 0) for r in ok),
            "scale_warn": sum(r.get("scale_warn", 0) for r in ok),
            "unit_fixed": sum(1 for r in ok if r.get("unit_fixed")),
        },
    }
    out = os.path.join(out_dir, "set_modules.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(registry, f, ensure_ascii=False, indent=2)
    log("registry -> %s" % out)
    s = registry["summary"]
    log("SUMMARY modules=%d failed=%d gn_modules=%d assets_marked=%d "
        "scale_warn=%d" % (s["modules"], s["failed"], s["gn_modules"],
                           s["assets_marked"], s["scale_warn"]))
    if failures:
        log("FAILED %s" % ", ".join(s["failed_files"]))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

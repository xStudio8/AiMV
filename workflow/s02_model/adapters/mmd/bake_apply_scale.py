"""bake_apply_scale.py —— 04 场景模块 Apply Scale 批量烘焙（清偿 scale_warn=900）。

Blender 5.3 无头：blender5.3 -b --factory-startup --python bake_apply_scale.py

模块清单来源：workflow/05_Set/set_modules.json（缺则扫 lib/env/*.blend，
排除 .bak/.blend1）。逐模块 open_mainfile 后对全部 MESH（排除 cs_*/WGT-）
执行 transform_apply(scale=True, location=False, rotation=False)。

安全策略（规格 3）：
  - scale 任一分量为 0 → 跳过打 WARN（apply 会退化几何）；
  - 带 ARMATURE modifier 的网格跳过（绑定权重依赖，防御性排除，
    04 环境模块一般无骨架）。

幂等：备份 <原名>.bak_scale（shutil.copy2，已存在跳过）。

坑位（mv_master_cams.py 头注全套）：import math/sys 别忘；
cs_*/WGT- 过滤；mathutils.Vector 单次调用。
"""
import bpy
import json
import math
import os
import shutil
import sys

# <工程根>（本文件在 workflow/s02_model/adapters/mmd/ 下，上溯 4 级到 Scripts/MV）
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                    "..", "..", "..", ".."))
PRO = os.path.join(ROOT, "Assets", "mv", "pro")
ENV_DIR = os.path.join(PRO, "lib", "env")
REGISTRY = os.path.join(PRO, "workflow", "05_Set", "set_modules.json")
CTRL_PREFIX = ("cs_", "WGT-", "wgt-")
SCALE_TOL = 0.001


def log(m):
    print("[BS] " + str(m), flush=True)


def module_list():
    """set_modules.json 优先，缺/坏则扫 lib/env/*.blend。"""
    if os.path.isfile(REGISTRY):
        try:
            with open(REGISTRY, "r", encoding="utf-8") as f:
                data = json.load(f)
            mods = data.get("modules") or []
            paths = []
            for m in mods:
                p = m.get("path") or os.path.join(ENV_DIR, m.get("file", ""))
                if os.path.isfile(p):
                    paths.append(p)
            if paths:
                log("REGISTRY modules=%d (%s)" % (len(paths), REGISTRY))
                return paths
            log("WARN registry empty -> fallback scan")
        except Exception as e:
            log("WARN registry read fail %s -> fallback scan" % e)
    paths = sorted(
        os.path.join(ENV_DIR, n) for n in os.listdir(ENV_DIR)
        if n.lower().endswith(".blend")
        and not n.endswith(".bak") and not n.endswith(".blend1")
        and os.path.isfile(os.path.join(ENV_DIR, n)))
    log("SCAN modules=%d (%s)" % (len(paths), ENV_DIR))
    return paths


def scale_deviant(o):
    return any(abs(v - 1.0) > SCALE_TOL for v in o.scale)


def has_armature_mod(o):
    return any(m.type == "ARMATURE" for m in o.modifiers)


def process(path):
    name = os.path.basename(path)
    st = {"applied": 0, "skipped_zero": 0, "skipped_armature": 0, "ok": False}
    try:
        bpy.ops.wm.open_mainfile(filepath=path)
    except Exception as e:
        log("FAIL open %s: %s" % (name, e))
        return st

    bak = path + ".bak_scale"
    if os.path.exists(bak):
        log("backup exists (idempotent skip): %s" % os.path.basename(bak))
        st["backup"] = "exists"
    else:
        shutil.copy2(path, bak)
        st["backup"] = "created"
        log("backup created: %s" % os.path.basename(bak))

    if bpy.context.view_layer.objects.active is None:
        bpy.context.view_layer.objects.active = next(
            iter(bpy.context.view_layer.objects), None)
    if bpy.context.object and bpy.context.object.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")

    targets = [o for o in bpy.data.objects
               if o.type == "MESH"
               and not o.name.startswith(CTRL_PREFIX)
               and scale_deviant(o)]
    for o in targets:
        if any(abs(v) < 1e-9 for v in o.scale):
            log("WARN zero-scale skip %s scale=%s" %
                (o.name, tuple(round(v, 4) for v in o.scale)))
            st["skipped_zero"] += 1
            continue
        if has_armature_mod(o):
            st["skipped_armature"] += 1
            continue
        try:
            bpy.ops.object.select_all(action="DESELECT")
            o.select_set(True)
            bpy.context.view_layer.objects.active = o
            bpy.ops.object.transform_apply(
                scale=True, location=False, rotation=False)
            st["applied"] += 1
        except Exception as e:
            log("WARN apply fail %s: %s" % (o.name, e))

    if st["applied"] > 0 or st.get("backup") == "created":
        bpy.ops.wm.save_mainfile(filepath=path, compress=False)

    # 复验：apply 后重查残余 scale 偏差
    residual = sum(1 for o in bpy.data.objects
                   if o.type == "MESH"
                   and not o.name.startswith(CTRL_PREFIX)
                   and scale_deviant(o))
    st["residual"] = residual
    log("%s applied=%d skipped=%d (%d zero + %d armature) backup=%s residual=%d"
        % (name, st["applied"],
           st["skipped_zero"] + st["skipped_armature"],
           st["skipped_zero"], st["skipped_armature"],
           st.get("backup", "-"), residual))
    st["ok"] = True
    return st


def main():
    paths = module_list()
    tot_a = tot_s = residual_total = 0
    k = 0
    for p in paths:
        st = process(p)
        tot_a += st["applied"]
        tot_s += st["skipped_zero"] + st["skipped_armature"]
        residual_total += st.get("residual", 0)
        if st["ok"]:
            k += 1
    log("SUMMARY applied_total=%d skipped_total=%d modules=%d"
        % (tot_a, tot_s, k))
    # RESIDUAL：各模块 process 内复验残余之和，应为 0
    log("RESIDUAL=%d" % residual_total)


if __name__ == "__main__":
    main()

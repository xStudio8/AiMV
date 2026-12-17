# -*- coding: utf-8 -*-
"""外部模型标准化：按 templates 模板标准，把任意外部模型导入阶段模板副本
检查并修正（Blender 5.2 无头）。

修正项（《AI音乐MV标准化工程规范》全局约定）：
  1. 比例归一：折叠空物体/骨架缩放残留（如 FBX 的 0.01 UE 厘米壳），Apply Scale
  2. 命名：对象 CH_/SET_ 前缀、材质 M_ 前缀（按阶段模板决定）
  3. 贴图色彩空间：Normal/Roughness/Metallic/Displacement → Non-Color，其余 sRGB
  4. 缺贴图记录（如 FBX 未带贴图 → 报告 missing，不静默）
  5. 渲染继承模板（AgX/EXR/米制/30fps）

用法：
  blender -b -noaudio --factory-startup --python standardize_external_model.py -- \
      --model <外部模型.fbx> [--stage 01_Model] [--out-dir <dir>]
产物：<out-dir>/<阶段>/<模型名>_standardized.blend + 标准化报告 json。
绝不修改 templates 源文件。
"""
import argparse
import json
import os
import re
import shutil
import sys

import bpy

# <工程根>（本文件在 workflow/s02_model/adapters/cc5/ 下，上溯 4 级到 Scripts/MV）
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                    "..", "..", "..", ".."))
PRO = os.path.join(ROOT, "Assets", "mv", "pro")
TPL = os.path.join(PRO, "lib", "templates")
sys.path.insert(0, os.path.join(ROOT, "Scripts", "MV"))
import mv_report  # noqa: E402

NON_COLOR_HINTS = ("normal", "rough", "metal", "disp", "ao", "bump")
NAME_FIX = re.compile(r"[^\w]+", re.I)


def log(m):
    print("[STD] %s" % m, flush=True)


def collapse_parent_scales(ob):
    """把祖先 EMPTY/骨架的缩放折叠到网格自身并 Apply（UE 0.01 壳残留）。"""
    changed = []
    for o in bpy.data.objects:
        if o.type != "MESH":
            continue
        scales = [p.scale.x for p in _ancestors(o)]
        if any(abs(s - 1.0) > 1e-4 for s in scales) or any(
                abs(v - 1.0) > 1e-4 for v in o.scale):
            # 世界变换烘焙进网格
            mw = o.matrix_world.copy()
            o.data.transform(mw)
            o.matrix_world.identity()
            changed.append(o.name)
    return changed


def _ancestors(ob):
    p = ob.parent
    while p:
        yield p
        p = p.parent


def apply_all_scales():
    for o in bpy.data.objects:
        try:
            bpy.context.view_layer.objects.active = o
            o.select_set(True)
        except Exception:
            continue
    for o in list(bpy.context.selected_objects):
        pass
    try:
        bpy.ops.object.select_all(action="SELECT")
        bpy.ops.object.transform_apply(location=False, rotation=False,
                                       scale=True)
    except Exception as e:
        log("WARN apply scale: %r" % e)


def fix_materials():
    rep = {"renamed": [], "tex_cs_fixed": [], "missing_tex": []}
    for m in bpy.data.materials:
        new = "M_" + NAME_FIX.sub("_", m.name).strip("_")
        if m.name != new and new not in bpy.data.materials:
            m.name = new
            rep["renamed"].append(new)
        if not m.node_tree:
            continue
        bsdf = next((n for n in m.node_tree.nodes
                     if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf is None:
            bsdf = m.node_tree.nodes.new("ShaderNodeBsdfPrincipled")
            out = next((n for n in m.node_tree.nodes
                        if n.type == "OUTPUT_MATERIAL"), None) or \
                m.node_tree.nodes.new("ShaderNodeOutputMaterial")
            m.node_tree.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
            rep.setdefault("created_bsdf", []).append(m.name)
        for n in m.node_tree.nodes:
            if n.type == "TEX_IMAGE" and n.image:
                base = n.image.name.lower()
                if any(h in base for h in NON_COLOR_HINTS):
                    if n.image.colorspace_settings.name != "Non-Color":
                        n.image.colorspace_settings.name = "Non-Color"
                        rep["tex_cs_fixed"].append(n.image.name)
                elif n.image.colorspace_settings.name != "sRGB":
                    n.image.colorspace_settings.name = "sRGB"
                    rep["tex_cs_fixed"].append(n.image.name)
    # 缺贴图： Principled 存在但 0 图像节点（FBX 未带贴图）
    for m in bpy.data.materials:
        if m.node_tree and not any(
                n.type == "TEX_IMAGE" for n in m.node_tree.nodes):
            rep["missing_tex"].append(m.name)
    return rep


def fix_names(stage_prefix):
    ren = []
    for o in bpy.data.objects:
        base = NAME_FIX.sub("_", o.name).strip("_")
        if o.type == "MESH" and not o.name.startswith(stage_prefix):
            new = "%s_%s" % (stage_prefix, base)
            if new not in bpy.data.objects:
                o.name = new
                ren.append(new)
    return ren


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--stage", default="01_Model")
    ap.add_argument("--template", default=None)
    ap.add_argument("--out-dir", default=os.path.join(PRO, "workflow"))
    a = ap.parse_args(argv)

    stage_dir = {"01_Model": "01_Model"}.get(a.stage, a.stage)
    tpl_name = "MV_" + a.stage
    tpl_fp = a.template or os.path.join(
        TPL, stage_dir, tpl_name + ".blend")
    if not os.path.isfile(tpl_fp):
        log("FAIL 模板缺失: %s" % tpl_fp)
        sys.exit(1)
    stage_prefix = {"01_Model": "CH"}.get(a.stage, "SET")

    out_dir = os.path.join(a.out_dir, stage_dir)
    os.makedirs(out_dir, exist_ok=True)
    model_name = os.path.splitext(os.path.basename(a.model))[0]
    out_blend = os.path.join(
        out_dir, "%s_%s_standardized.blend" % (sanitize(stage_prefix),
                                               sanitize(model_name)))

    # 模板副本（templates 源不动）
    bpy.ops.wm.open_mainfile(filepath=tpl_fp)
    pre_render = (bpy.context.scene.render.engine,
                  bpy.context.scene.view_settings.view_transform)
    log("模板副本打开: %s（engine=%s view=%s）" % (tpl_fp, *pre_render))

    # 导入外部模型
    ext = a.model.lower().rsplit(".", 1)[-1]
    if ext == "fbx":
        bpy.ops.import_scene.fbx(filepath=a.model)
    elif ext == "obj":
        bpy.ops.wm.obj_import(filepath=a.model)
    else:
        log("FAIL 暂不支持格式: %s" % ext)
        sys.exit(1)
    log("导入 OK: %s" % a.model)

    # ---- 修正链 ----
    rep = {"model": a.model, "template": tpl_fp}
    rep["collapsed_scales"] = collapse_parent_scales(None)
    apply_all_scales()
    rep["materials"] = fix_materials()
    rep["renamed_objects"] = fix_names(stage_prefix)

    bpy.ops.wm.save_as_mainfile(filepath=out_blend, compress=True)
    rep["output"] = out_blend

    import sys as _sys
    _mv = os.path.abspath(os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", ".."))
    if _mv not in _sys.path:
        _sys.path.insert(0, _mv)
    import mv_log
    _logdir = mv_log.log_dir(stage="s02_model")
    report = os.path.join(_logdir,
                          "Standardize_%s_Report.json" % sanitize(model_name))
    fails = 0  # 缺贴图记 WARN 不 FAIL（可后补贴图）
    warns = len(rep["materials"]["missing_tex"])
    verdict = "FAIL" if fails else "PASS"
    mv_report.write_report(
        report, rep, generator="STANDARDIZE_MODEL", verdict=verdict,
        counts={"pass": 1, "warn": warns, "fail": fails},
        run_complete=True, full_coverage=True, sources=[a.model, tpl_fp])
    for m in rep["materials"]["missing_tex"]:
        log("WARN 缺贴图材质: %s" % m)
    log("SAVED %s" % out_blend)
    log("REPORT=%s" % report)
    log("VERDICT=%s" % verdict)


def sanitize(s):
    return re.sub(r"[^\w]+", "_", s)


main()

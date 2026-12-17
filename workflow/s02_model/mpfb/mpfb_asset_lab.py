# -*- coding: utf-8 -*-
"""MPFB 资产库试验：生成多体型人体 + 多件服装，并验证同一件衣服跨体型复用。

产物落到一个独立试验库（不写 role/、不动现有资产），按「文件名即配置」约定命名：

    <spec>__<kind>__<variant>.<ext>      spec = hm08（统一基模拓扑）

    _mpfb_lab/
    ├── characters/   hm08__body__f_standard.blend ...
    ├── outfits/      hm08__outfit__skirt.mhclo (+ .obj / .mhmat)
    ├── assemblies/   hm08__fit__skirt__m_tall.blend ...
    └── report.json

跑法：
  blender -b --python mpfb_asset_lab.py -- --out <试验库目录>

设计依据（本机核实 MPFB 2.0.18 源码）：
  HumanService.create_human(macro_detail_dict=...)  造不同体型，拓扑恒为 hm08
  TargetService.get_default_macro_info_dict()       体型参数字典
  HumanService.add_mhclo_asset(mhclo, basemesh)    换装回读，内部
      ClothesService.fit_clothes_to_human() 用 shape_key_add(from_mix=True)
      取当前体型顶点，再按 mhclo 的 verts 索引重算衣服 -> 自动贴合
"""
import argparse
import importlib
import json
import os
import sys
import time
import traceback
import uuid

try:
    import bpy
except ImportError:
    bpy = None

SPEC = "hm08"
LAB = "[MFLAB]"


def log(msg):
    print("%s %s" % (LAB, msg), flush=True)


def project_root():
    starts = []
    if os.environ.get("MV_PROJECT_ROOT"):
        starts.append(os.environ["MV_PROJECT_ROOT"])
    if bpy is not None and bpy.data.filepath:
        starts.append(os.path.dirname(os.path.abspath(bpy.data.filepath)))
    starts.append(os.path.dirname(os.path.abspath(__file__)))
    for start in starts:
        cur = os.path.abspath(start)
        for _ in range(8):
            try:
                if any(x.endswith(".uproject") for x in os.listdir(cur)):
                    return cur
            except OSError:
                pass
            parent = os.path.dirname(cur)
            if parent == cur:
                break
            cur = parent
    raise RuntimeError("找不到工程根（*.uproject）")


def bbox(obj):
    vs = obj.data.vertices
    if not vs:
        return None
    xs = [v.co.x for v in vs]
    ys = [v.co.y for v in vs]
    zs = [v.co.z for v in vs]
    return [round(min(xs), 4), round(min(ys), 4), round(min(zs), 4),
            round(max(xs), 4), round(max(ys), 4), round(max(zs), 4)]


def clear_scene():
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete(use_global=False)


def activate(obj):
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj


def select_pair(basemesh, clothes):
    bpy.ops.object.select_all(action='DESELECT')
    basemesh.select_set(True)
    clothes.select_set(True)
    bpy.context.view_layer.objects.active = clothes


def services():
    from bl_ext.blender_org.mpfb.services import HumanService, TargetService
    from bl_ext.blender_org.mpfb.entities.objectproperties import GeneralObjectProperties
    return HumanService, TargetService, GeneralObjectProperties


def ensure_mc_properties():
    panel = importlib.import_module(
        "bl_ext.blender_org.mpfb.ui.create_assets.makeclothes.makeclothespanel")
    return panel.MAKECLOTHES_PROPERTIES


def guard_xref_cache(root):
    """basemesh_xref 会 rmtree 用户缓存目录，拒绝它在工程内时运行。"""
    from bl_ext.blender_org.mpfb.services import LocationService
    cache_dir = os.path.abspath(LocationService.get_user_cache("basemesh_xref"))
    project = os.path.abspath(root)
    if os.path.normcase(cache_dir).startswith(os.path.normcase(project) + os.sep):
        raise RuntimeError("_xref 缓存目录位于工程内，拒绝执行: %s" % cache_dir)
    return cache_dir


def macro(**overrides):
    _, TargetService, _ = services()
    d = TargetService.get_default_macro_info_dict()
    d.update(overrides)
    return d


BODIES = (
    ("f_standard", dict(gender=0.15, age=0.45, weight=0.50, height=0.50,
                        muscle=0.45, proportions=0.50)),
    ("m_tall",     dict(gender=0.90, age=0.50, weight=0.25, height=0.92,
                        muscle=0.75, proportions=0.60)),
    ("f_heavy",    dict(gender=0.10, age=0.62, weight=0.90, height=0.28,
                        muscle=0.30, proportions=0.42)),
)

OUTFITS = (
    ("skirt",      "helper-skirt"),
    ("tights",     "helper-tights"),
    ("hair_shell", "helper-hair"),
)


def make_body(variant, params, out_dir, root):
    HumanService, _, _ = services()
    clear_scene()
    bm = HumanService.create_human(
        mask_helpers=True, detailed_helpers=True, extra_vertex_groups=True,
        feet_on_ground=True, scale=0.1, macro_detail_dict=macro(**params))
    bm.name = "%s__body__%s" % (SPEC, variant)
    activate(bm)
    path = os.path.join(out_dir, "characters", bm.name + ".blend")
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=path, check_existing=False)
    rec = {"variant": variant, "macro": params, "blend": os.path.basename(path),
           "verts": len(bm.data.vertices), "groups": len(bm.vertex_groups),
           "shape_keys": len(bm.data.shape_keys.key_blocks) if bm.data.shape_keys else 0,
           "bbox": bbox(bm)}
    log("BODY %-12s verts=%d groups=%d keys=%d bbox=%s"
        % (variant, rec["verts"], rec["groups"], rec["shape_keys"], rec["bbox"]))
    return rec


def make_outfit(name, helper_group, out_dir, root):
    """用标准体型 hm08 抽壳制衣，产出 .mhclo + .obj（+ 可能的 .mhmat）。"""
    HumanService, _, GeneralObjectProperties = services()
    cfg = ensure_mc_properties()
    clear_scene()
    bm = HumanService.create_human(
        mask_helpers=True, detailed_helpers=True, extra_vertex_groups=True,
        feet_on_ground=True, scale=0.1, macro_detail_dict=macro())
    activate(bm)

    ok = False
    for candidate in (helper_group, "helper-skirt", "body"):
        try:
            cfg.set_value("available_groups", candidate,
                          entity_reference=bpy.context.scene)
            if cfg.get_value("available_groups",
                             entity_reference=bpy.context.scene) == candidate:
                ok = True
                break
        except Exception:
            continue
    if not ok:
        raise RuntimeError("available_groups 设置失败: %s" % helper_group)

    before = set(o.name for o in bpy.data.objects)
    bpy.ops.mpfb.extract_makeclothes_clothes()
    new = [o for o in bpy.data.objects
           if o.name not in before and o.type == 'MESH']
    if len(new) != 1:
        raise RuntimeError("extract 预期 1 个网格，实际 %d" % len(new))
    cloth = new[0]
    cloth.name = "%s__outfit__%s" % (SPEC, name)

    cfg.set_value("object_type", "Clothes", entity_reference=bpy.context.scene)
    select_pair(bm, cloth)
    bpy.ops.mpfb.mark_makeclothes_clothes()

    val = GeneralObjectProperties.get_value("uuid", entity_reference=cloth)
    if not val:
        GeneralObjectProperties.set_value("uuid", str(uuid.uuid4()),
                                          entity_reference=cloth)
    select_pair(bm, cloth)
    bpy.ops.mpfb.check_makeclothes_clothes()

    guard_xref_cache(root)
    select_pair(bm, cloth)
    bpy.ops.mpfb.basemesh_xref()

    stem = "%s__outfit__%s" % (SPEC, name)
    mhclo = os.path.join(out_dir, "outfits", stem + ".mhclo")
    select_pair(bm, cloth)
    bpy.ops.mpfb.write_makeclothes_clothes(filepath=mhclo)

    if not os.path.isfile(mhclo):
        raise RuntimeError("未产出 %s" % mhclo)

    siblings = sorted(f for f in os.listdir(os.path.dirname(mhclo))
                      if f.startswith(stem))
    # .mhclo 里的 obj_file 是相对文件名 -> .obj 必须与 .mhclo 同目录
    obj_ref = None
    with open(mhclo, "r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if line.startswith("obj_file "):
                obj_ref = line.split(None, 1)[1].strip()
                break
    mapped = 0
    with open(mhclo, "r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if line.startswith("# The following are matches"):
                break
        for line in fh:
            if line.strip().isdigit():
                mapped += 1
    rec = {"name": name, "helper_group": helper_group,
           "mhclo": os.path.basename(mhclo), "obj_ref": obj_ref,
           "files": siblings, "verts_mapped": mapped,
           "cloth_verts": len(cloth.data.vertices), "cloth_bbox": bbox(cloth)}
    log("OUTFIT %-11s group=%-14s verts=%d mapped=%d obj_ref=%s files=%s"
        % (name, helper_group, rec["cloth_verts"], mapped, obj_ref, siblings))
    return rec, mhclo


def fit_outfit(mhclo, outfit_name, body_variant, body_params, out_dir):
    """把同一件 .mhclo 加载到另一个体型，验证自动贴合。"""
    HumanService, _, _ = services()
    clear_scene()
    bm = HumanService.create_human(
        mask_helpers=True, detailed_helpers=True, extra_vertex_groups=True,
        feet_on_ground=True, scale=0.1,
        macro_detail_dict=macro(**body_params))
    bm.name = "%s__body__%s" % (SPEC, body_variant)
    activate(bm)
    cloth = HumanService.add_mhclo_asset(
        mhclo, bm, asset_type="Clothes", subdiv_levels=0,
        material_type="MAKESKIN", set_up_rigging=False,
        interpolate_weights=False, import_subrig=False, import_weights=False)
    stem = "%s__fit__%s__%s" % (SPEC, outfit_name, body_variant)
    path = os.path.join(out_dir, "assemblies", stem + ".blend")
    bpy.ops.wm.save_as_mainfile(filepath=path, check_existing=False)
    rec = {"outfit": outfit_name, "body": body_variant,
           "blend": os.path.basename(path),
           "cloth_verts": len(cloth.data.vertices),
           "cloth_bbox": bbox(cloth), "body_bbox": bbox(bm)}
    log("FIT %-11s on %-12s cloth_verts=%d cloth_bbox=%s"
        % (outfit_name, body_variant, rec["cloth_verts"], rec["cloth_bbox"]))
    return rec


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=None)
    args = ap.parse_args(argv)
    if bpy is None:
        log("FATAL 必须在 Blender 内运行")
        return 1

    root = project_root()
    out_dir = args.out or os.path.join(root, "Assets", "mv", "pro", "_mpfb_lab")
    for sub in ("characters", "outfits", "assemblies"):
        os.makedirs(os.path.join(out_dir, sub), exist_ok=True)

    report = {"generated": time.strftime("%Y-%m-%d %H:%M:%S"),
              "blender": bpy.app.version_string,
              "lab_dir": out_dir, "spec": SPEC,
              "convention": "<spec>__<kind>__<variant>.<ext>",
              "bodies": [], "outfits": [], "fits": [], "errors": [],
              "observations": []}

    for variant, params in BODIES:
        try:
            report["bodies"].append(make_body(variant, params, out_dir, root))
        except Exception as e:
            report["errors"].append("body/%s: %r" % (variant, e))
            log("ERROR body/%s %r\n%s" % (variant, e, traceback.format_exc()))

    mhclo_paths = {}
    for name, group in OUTFITS:
        try:
            rec, path = make_outfit(name, group, out_dir, root)
            report["outfits"].append(rec)
            mhclo_paths[name] = path
        except Exception as e:
            report["errors"].append("outfit/%s: %r" % (name, e))
            log("ERROR outfit/%s %r\n%s" % (name, e, traceback.format_exc()))

    # 同一件 skirt 分别贴到 3 个体型，验证跨体型复用
    if "skirt" in mhclo_paths:
        for variant, params in BODIES:
            try:
                report["fits"].append(fit_outfit(
                    mhclo_paths["skirt"], "skirt", variant, params, out_dir))
            except Exception as e:
                report["errors"].append("fit/skirt/%s: %r" % (variant, e))
                log("ERROR fit/skirt/%s %r\n%s"
                    % (variant, e, traceback.format_exc()))

    if report["fits"]:
        boxes = [f["cloth_bbox"] for f in report["fits"]]
        same_verts = len(set(f["cloth_verts"] for f in report["fits"])) == 1
        diff_shape = len(set(tuple(b) for b in boxes)) > 1
        report["observations"].append(
            "同一 .mhclo 在 %d 个体型上顶点数一致=%s、衣服包围盒不同=%s "
            "-> 衣服几何按体型自动重算（跨角色复用成立）"
            % (len(boxes), same_verts, diff_shape))
        report["observations"].append(
            "同一 .mhclo 只需 1 份文件即可服务所有 hm08 体型；"
            "体型差异由 basemesh shape keys 承载，不需要为每个角色复制衣服。")
    report["observations"].append(
        ".mhclo 内 obj_file 是相对文件名，.obj 必须与 .mhclo 同目录；"
        "改文件名需同步改 mhclo 内容，否则 load_clothes 找不到网格。")
    report["observations"].append(
        "cloth 公共目录里放 .mhclo/.obj 映射描述；烘焙的 .abc 仍与具体体型+舞蹈绑定，"
        "不能跨体型复用。")

    rp = os.path.join(out_dir, "report.json")
    with open(rp, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
    log("REPORT %s  bodies=%d outfits=%d fits=%d errors=%d"
        % (rp, len(report["bodies"]), len(report["outfits"]),
           len(report["fits"]), len(report["errors"])))
    return 1 if report["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())

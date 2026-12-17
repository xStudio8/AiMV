# -*- coding: utf-8 -*-
"""B 阶段：在 role/hm08/ 里补 face 换脸资产 + 材质(.mhmat) + 骨架，产出可出片 assemblies。

跑法:
  blender -b --python mpfb_asset_lab_b.py -- --root <role/hm08 目录>

产物:
  face/    hm08__face__<variant>.mhclo + .obj + .mhmat   (换脸/换头部件)
  outfit/  给已有 .mhclo 补 .mhmat（若缺）
  body/    不变
  _tmp/    hm08__fit__<outfit>__<body>.blend  带 default 骨架+材质+衣服+相机灯
  _tmp/    hm08__fit__*.png                   实际渲染出的一帧（可出片证据）

约定: <spec>__<kind>__<variant>.<ext>，spec=hm08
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
LAB = "[MFLAB-B]"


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
    raise RuntimeError("找不到工程根")


def macro(**overrides):
    from bl_ext.blender_org.mpfb.services import TargetService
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

FACE_PARTS = (
    ("eyes_l",    "helper-l-eye",        "Eyes"),
    ("eyes_r",    "helper-r-eye",        "Eyes"),
    ("lashes_l",  "helper-l-eyelashes-1", "Eyelashes"),
    ("teeth_up",  "helper-upper-teeth",  "Teeth"),
    ("tongue",    "helper-tongue",       "Tongue"),
    ("hair_cap",  "helper-hair",         "Hair"),
)

OUTFIT_PARTS = (
    ("skirt",      "helper-skirt",   "Clothes"),
    ("tights",     "helper-tights",  "Clothes"),
    ("hair_shell", "helper-hair",    "Clothes"),
)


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


def mc_props():
    panel = importlib.import_module(
        "bl_ext.blender_org.mpfb.ui.create_assets.makeclothes.makeclothespanel")
    return panel.MAKECLOTHES_PROPERTIES


def guard_xref_cache(root):
    from bl_ext.blender_org.mpfb.services import LocationService
    cd = os.path.abspath(LocationService.get_user_cache("basemesh_xref"))
    proj = os.path.abspath(root)
    if os.path.normcase(cd).startswith(os.path.normcase(proj) + os.sep):
        raise RuntimeError("_xref 缓存位于工程内，拒绝执行: %s" % cd)
    return cd


def make_cloth_material(cloth, name, color):
    """建 makeskin 节点树材质：identify_material 才会返回 'makeskin'，
    write_makeclothes_clothes 才写 .mhmat（Principled 只会被识别为 gameengine）。

    diffuseIntensity 是判 makeskin 的唯一依据，但模板里它的 create 绑定
    $has_diffuse；置 true 会同时建出无 image 的 diffuseTexture，导致
    check_that_all_textures_are_saved() 直接报错、.mhmat 反而写不出来。
    所以保持 has_diffuse=false，单独补一个不带贴图的 diffuseIntensity 节点。
    """
    from bl_ext.blender_org.mpfb.services import MaterialService
    from bl_ext.blender_org.mpfb.entities.material.makeskinmaterial import MakeSkinMaterial
    mat = MaterialService.create_empty_material(name, cloth)
    msm = MakeSkinMaterial()
    msm.apply_node_tree(mat, template_values={
        "has_aomap": "false", "aomap_filename": '""',
        "has_bumpmap": "false", "bumpmap_filename": '""',
        "has_diffuse": "false", "diffuse_filename": '""',
        "has_displacementmap": "false", "displacementmap_filename": '""',
        "has_emissionColorMap": "false", "emissionColorMap_filename": '""',
        "has_emissionStrengthMap": "false", "emissionStrengthMap_filename": '""',
        "has_metallicmap": "false", "metallicmap_filename": '""',
        "has_normalmap": "false", "normalmap_filename": '""',
        "has_opacitymap": "false", "opacitymap_filename": '""',
        "has_roughnessmap": "false", "roughnessmap_filename": '""',
        "has_specularmap": "false", "specularmap_filename": '""',
        "has_subsurfaceStrengthMap": "false", "subsurfaceStrengthMap_filename": '""',
        "has_transmissionmap": "false", "transmissionmap_filename": '""',
        "bump_or_normal": "false",
        "diffuseColor": "[%s, %s, %s, 1.0]" % color,
    })

    nodes = mat.node_tree.nodes
    di = nodes.get("diffuseIntensity")
    if di is None:
        try:
            di = nodes.new("ShaderNodeMixRGB")
        except (TypeError, RuntimeError):
            di = nodes.new("ShaderNodeValue")
        di.name = "diffuseIntensity"
        di.label = "diffuse intensity"
    c1 = di.inputs.get("Color1")
    if c1 is not None:
        c1.default_value = (*color, 1.0)
    fac = di.inputs.get("Fac")
    if fac is not None:
        fac.default_value = 1.0

    bsdf = next((n for n in nodes if n.type == 'BSDF_PRINCIPLED'), None)
    if bsdf:
        base = bsdf.inputs.get("Base Color")
        if base is not None:
            base.default_value = (*color, 1.0)
    mat.diffuse_color = (*color, 1.0)
    return mat


def make_face(part_name, helper_group, asset_type, root, out_dir,
              kind="face"):
    """抽 helper 组 -> .mhclo/.obj/.mhmat，命名 hm08__<kind>__<part>。"""
    from bl_ext.blender_org.mpfb.services import HumanService
    from bl_ext.blender_org.mpfb.entities.objectproperties import GeneralObjectProperties
    cfg = mc_props()
    clear_scene()
    bm = HumanService.create_human(
        mask_helpers=True, detailed_helpers=True, extra_vertex_groups=True,
        feet_on_ground=True, scale=0.1, macro_detail_dict=macro())
    activate(bm)

    ok = False
    for cand in (helper_group, "helper-skirt", "body"):
        try:
            cfg.set_value("available_groups", cand,
                          entity_reference=bpy.context.scene)
            if cfg.get_value("available_groups",
                             entity_reference=bpy.context.scene) == cand:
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
        raise RuntimeError("extract 预期 1 网格，实际 %d" % len(new))
    cloth = new[0]
    stem = "%s__%s__%s" % (SPEC, kind, part_name)
    cloth.name = stem
    make_cloth_material(cloth, stem + "_mat", (0.78, 0.62, 0.55))

    cfg.set_value("object_type", asset_type, entity_reference=bpy.context.scene)
    cfg.set_value("save_material", True, entity_reference=bpy.context.scene)
    select_pair(bm, cloth)
    bpy.ops.mpfb.mark_makeclothes_clothes()

    if not GeneralObjectProperties.get_value("uuid", entity_reference=cloth):
        GeneralObjectProperties.set_value("uuid", str(uuid.uuid4()),
                                          entity_reference=cloth)
    select_pair(bm, cloth)
    bpy.ops.mpfb.check_makeclothes_clothes()

    guard_xref_cache(root)
    select_pair(bm, cloth)
    bpy.ops.mpfb.basemesh_xref()

    mhclo = os.path.join(out_dir, kind, stem + ".mhclo")
    select_pair(bm, cloth)
    bpy.ops.mpfb.write_makeclothes_clothes(filepath=mhclo)
    if not os.path.isfile(mhclo):
        raise RuntimeError("未产出 %s" % mhclo)
    files = sorted(f for f in os.listdir(os.path.dirname(mhclo))
                   if f.startswith(stem))
    rec = {"kind": kind, "name": part_name, "helper_group": helper_group,
           "asset_type": asset_type, "verts": len(cloth.data.vertices),
           "files": files, "has_mhmat": any(f.endswith(".mhmat") for f in files)}
    log("PART %-6s %-10s group=%-22s verts=%-5d mhmat=%s files=%s"
        % (kind, part_name, helper_group, rec["verts"],
           rec["has_mhmat"], files))
    return rec


def add_rig(bm, rig_name="default"):
    from bl_ext.blender_org.mpfb.services import HumanService
    rig = HumanService.add_builtin_rig(bm, rig_name, import_weights=True)
    if rig is None:
        raise RuntimeError("add_builtin_rig(%s) 返回 None" % rig_name)
    return rig


def build_assembly(body_variant, body_params, outfit_path, root, out_dir):
    """带骨架 + 材质 + 衣服 + 相机/灯的装配体，并渲一帧 PNG。"""
    from bl_ext.blender_org.mpfb.services import HumanService
    clear_scene()
    bm = HumanService.create_human(
        mask_helpers=True, detailed_helpers=True, extra_vertex_groups=True,
        feet_on_ground=True, scale=0.1,
        macro_detail_dict=macro(**body_params))
    bm.name = "%s__body__%s" % (SPEC, body_variant)

    rig = add_rig(bm)
    cloth = HumanService.add_mhclo_asset(
        outfit_path, bm, asset_type="Clothes", subdiv_levels=0,
        material_type="MAKESKIN", set_up_rigging=True,
        interpolate_weights=True, import_subrig=True, import_weights=True)
    # 确保衣服有材质（.mhmat 存在时由插件写入；缺失时补一个可视材质）
    if not cloth.data.materials:
        from bl_ext.blender_org.mpfb.services import MaterialService
        m = MaterialService.create_empty_material("cloth_fallback", cloth)
        bsdf = next((n for n in m.node_tree.nodes
                     if n.type == 'BSDF_PRINCIPLED'), None)
        if bsdf:
            bsdf.inputs["Base Color"].default_value = (0.35, 0.55, 0.78, 1.0)

    # 人体材质
    if not bm.data.materials:
        from bl_ext.blender_org.mpfb.services import MaterialService
        m = MaterialService.create_empty_material("skin_fallback", bm)
        bsdf = next((n for n in m.node_tree.nodes
                     if n.type == 'BSDF_PRINCIPLED'), None)
        if bsdf:
            bsdf.inputs["Base Color"].default_value = (0.82, 0.66, 0.56, 1.0)

    # 场景：地面 + 相机 + 灯（无头渲染需要）
    bpy.ops.mesh.primitive_plane_add(size=6, location=(0, 0, 0))
    ground = bpy.context.object
    ground.name = "Ground"
    bpy.ops.object.camera_add(location=(2.6, -3.4, 1.9))
    cam = bpy.context.object
    cam.name = "Camera"
    direction = (0.0, 0.0, 0.95)  # 注视人物中部
    import mathutils
    cam.rotation_euler = (mathutils.Vector(direction) - cam.location).to_track_quat('-Z', 'Y').to_euler()
    bpy.context.scene.camera = cam
    for loc, energy in (((3, -3, 4), 900), ((-3, 1, 3), 500)):
        bpy.ops.object.light_add(type='AREA', location=loc)
        lt = bpy.context.object
        lt.data.energy = energy
        lt.data.size = 4.0

    scene = bpy.context.scene
    try:
        scene.render.engine = 'BLENDER_EEVEE_NEXT'
    except TypeError:
        scene.render.engine = 'BLENDER_EEVEE'
    scene.render.resolution_x = 480
    scene.render.resolution_y = 480
    scene.render.resolution_percentage = 100
    scene.world.color = (0.12, 0.12, 0.14)

    stem = "%s__fit__skirt__%s" % (SPEC, body_variant)
    blend = os.path.join(out_dir, "_tmp", stem + ".blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend, check_existing=False)

    png = os.path.join(out_dir, "_tmp", stem + ".png")
    scene.render.filepath = png
    scene.render.image_settings.file_format = 'PNG'
    bpy.ops.render.render(write_still=True)

    rec = {"body": body_variant, "blend": os.path.basename(blend),
           "png": os.path.basename(png),
           "rig": rig.name, "rig_bones": len(rig.data.bones),
           "cloth_materials": len(cloth.data.materials),
           "body_materials": len(bm.data.materials),
           "png_bytes": os.path.getsize(png) if os.path.isfile(png) else 0}
    log("ASSEMBLY %-12s rig=%s bones=%d cloth_mat=%d body_mat=%d png=%d B"
        % (body_variant, rec["rig"], rec["rig_bones"],
           rec["cloth_materials"], rec["body_materials"], rec["png_bytes"]))
    return rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=None)
    args = ap.parse_args(sys.argv[sys.argv.index("--") + 1:]
                         if "--" in sys.argv else sys.argv[1:])
    if bpy is None:
        log("FATAL 必须在 Blender 内运行")
        return 1
    root = project_root()
    out_dir = args.root or os.path.join(root, "Assets", "mv", "pro", "lib", "char", SPEC)
    os.makedirs(os.path.join(out_dir, "face"), exist_ok=True)
    os.makedirs(os.path.join(out_dir, "_tmp"), exist_ok=True)
    bpy.context.preferences.filepaths.save_version = 0

    report = {"generated": time.strftime("%Y-%m-%d %H:%M:%S"),
              "blender": bpy.app.version_string, "root": out_dir,
              "faces": [], "outfits": [], "assemblies": [], "errors": []}

    for name, group, atype in FACE_PARTS:
        try:
            report["faces"].append(
                make_face(name, group, atype, root, out_dir, kind="face"))
        except Exception as e:
            report["errors"].append("face/%s: %r" % (name, e))
            log("ERROR face/%s %r\n%s" % (name, e, traceback.format_exc()))

    for name, group, atype in OUTFIT_PARTS:
        try:
            report["outfits"].append(
                make_face(name, group, atype, root, out_dir, kind="outfit"))
        except Exception as e:
            report["errors"].append("outfit/%s: %r" % (name, e))
            log("ERROR outfit/%s %r\n%s" % (name, e, traceback.format_exc()))

    outfit = os.path.join(out_dir, "outfit", SPEC + "__outfit__skirt.mhclo")
    if not os.path.isfile(outfit):
        report["errors"].append("missing outfit: %s" % outfit)
    else:
        for variant, params in BODIES:
            try:
                report["assemblies"].append(
                    build_assembly(variant, params, outfit, root, out_dir))
            except Exception as e:
                report["errors"].append("assembly/%s: %r" % (variant, e))
                log("ERROR assembly/%s %r\n%s"
                    % (variant, e, traceback.format_exc()))

    rp = os.path.join(root, "Scripts", "MV", "..", "..", "Saved", "MV", "Log",
                      time.strftime("%Y%m%d"), "s02_model", "mpfb_asset_lab_b_report.json")
    os.makedirs(os.path.dirname(rp), exist_ok=True)
    with open(rp, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
    log("REPORT %s faces=%d assemblies=%d errors=%d"
        % (rp, len(report["faces"]), len(report["assemblies"]),
           len(report["errors"])))
    return 1 if report["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())

# -*- coding: utf-8 -*-
"""把 lib/char/hm08/ 的角色 + 服装 + 换脸部件装配成 Assets/mv/pro/lib/char/mpfb.blend。

跑法:
  blender -b --python make_mpfb_blend.py -- --build
  blender -b Assets/mv/pro/lib/char/mpfb.blend --python make_mpfb_blend.py -- --verify

约定: <spec>__<kind>__<variant>.<ext>，spec=hm08。服装/换脸资产由目录 glob
发现，不写 JSON 清单；新增 .mhclo 放进对应目录即自动进工程。
body/*.blend 是裸 basemesh 存档（无骨架），装配改用 HumanService.create_human()
按同名 macro 重建，保证 add_builtin_rig / add_mhclo_asset 所需的 MPFB 属性完整。

产物:
  Assets/mv/pro/lib/char/mpfb.blend
  log/<YYYYMMDD>/mpfb_blend_preview.png
  log/<YYYYMMDD>/make_mpfb_blend_report.json
  log/<YYYYMMDD>/verify_mpfb_blend_report.json
"""
import argparse
import json
import os
import re
import sys
import time
import traceback

try:
    import bpy
except ImportError:
    bpy = None

SPEC = "hm08"
LAB = "[MPFB-BLEND]"

BODIES = (
    ("f_standard", -2.6, dict(gender=0.15, age=0.45, weight=0.50, height=0.50,
                              muscle=0.45, proportions=0.50)),
    ("m_tall",      0.0, dict(gender=0.90, age=0.50, weight=0.25, height=0.92,
                              muscle=0.75, proportions=0.60)),
    ("f_heavy",     2.6, dict(gender=0.10, age=0.62, weight=0.90, height=0.28,
                              muscle=0.30, proportions=0.42)),
)

# 与 outfit/hair_shell 同为 helper-hair 抽壳，同时挂上会叠两层完全重合的几何
SKIP_FACE = frozenset(("hair_cap",))
RIG_NAME = "default"
PREVIEW_SIZE = (1200, 600)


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


def asset_root(root):
    return os.path.join(root, "Assets", "mv", "pro", "lib", "char", SPEC)


def log_dir(root):
    return os.path.join(root, "Scripts", "MV", "..", "..", "Saved", "MV", "Log",
                        time.strftime("%Y%m%d"), "s02_model")


def write_report(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
    log("REPORT %s" % path)


def discover(role_dir, kind):
    """<spec>__<kind>__<variant>.mhclo -> [(variant, path)]，文件名即配置。"""
    folder = os.path.join(role_dir, kind)
    found = []
    if not os.path.isdir(folder):
        return found
    pat = re.compile(r"^%s__%s__(.+)\.mhclo$" % (re.escape(SPEC), re.escape(kind)))
    for fn in sorted(os.listdir(folder)):
        m = pat.match(fn)
        if m:
            variant = m.group(1)
            if kind == "face" and variant in SKIP_FACE:
                continue
            mhclo = os.path.join(folder, fn)
            obj = os.path.join(folder, m.group(0).replace(".mhclo", ".obj"))
            mhmat = os.path.join(folder, m.group(0).replace(".mhclo", ".mhmat"))
            missing = [os.path.basename(p) for p in (obj, mhmat)
                       if not os.path.isfile(p)]
            found.append({"kind": kind, "variant": variant, "mhclo": mhclo,
                          "missing": missing})
    return found


def macro(**overrides):
    from bl_ext.blender_org.mpfb.services import TargetService
    d = TargetService.get_default_macro_info_dict()
    d.update(overrides)
    return d


def clear_scene():
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete(use_global=False)


def fallback_material(obj, name, color):
    from bl_ext.blender_org.mpfb.services import MaterialService
    mat = MaterialService.create_empty_material(name, obj)
    bsdf = next((n for n in mat.node_tree.nodes
                 if n.type == 'BSDF_PRINCIPLED'), None)
    if bsdf:
        base = bsdf.inputs.get("Base Color")
        if base is not None:
            base.default_value = (*color, 1.0)
    return len(obj.data.materials)


def load_part(mhclo, bm):
    """加载 .mhclo；若带 rigging 的完整参数失败，降级为纯几何贴合。"""
    from bl_ext.blender_org.mpfb.services import HumanService
    attempts = (
        dict(asset_type="Clothes", subdiv_levels=0, material_type="MAKESKIN",
             set_up_rigging=True, interpolate_weights=True,
             import_subrig=False, import_weights=True),
        dict(asset_type="Clothes", subdiv_levels=0, material_type="MAKESKIN",
             set_up_rigging=False, interpolate_weights=False,
             import_subrig=False, import_weights=False),
    )
    last = None
    for mode, kw in enumerate(attempts):
        try:
            obj = HumanService.add_mhclo_asset(mhclo, bm, **kw)
            if obj is not None:
                return obj, mode, len(obj.data.materials)
        except Exception as exc:
            last = exc
    raise RuntimeError("加载失败 %s: %r" % (os.path.basename(mhclo), last))


def make_collection(name, objs):
    coll = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(coll)
    for obj in objs:
        for old in list(obj.users_collection):
            old.objects.unlink(obj)
        coll.objects.link(obj)
    return coll


def place_group(objs, offset_x):
    """只移动组内顶层对象，子对象随 parent 一起走。"""
    inside = set(o.as_pointer() for o in objs)
    roots = [o for o in objs
             if o.parent is None or o.parent.as_pointer() not in inside]
    for obj in roots:
        obj.location.x += offset_x
    return [o.name for o in roots]


def make_stage():
    import mathutils
    bpy.ops.mesh.primitive_plane_add(size=20, location=(0, 0, 0))
    ground = bpy.context.object
    ground.name = "Stage_Ground"
    bpy.ops.object.camera_add(location=(0, -9.0, 2.2))
    cam = bpy.context.object
    cam.name = "Stage_Camera"
    cam.data.lens = 28
    cam.rotation_euler = (
        mathutils.Vector((0.0, 0.0, 1.0)) - cam.location
    ).to_track_quat('-Z', 'Y').to_euler()
    bpy.context.scene.camera = cam
    lights = []
    for loc, energy in (((-4, -4, 5), 1100), ((4, -4, 5), 1100), ((0, 3, 4), 700)):
        bpy.ops.object.light_add(type='AREA', location=loc)
        lt = bpy.context.object
        lt.name = "Stage_Light_%d" % len(lights)
        lt.data.energy = energy
        lt.data.size = 6.0
        lights.append(lt)
    return make_collection("hm08__stage", [ground, cam] + lights)


def configure_render(scene):
    try:
        scene.render.engine = 'BLENDER_EEVEE_NEXT'
    except TypeError:
        scene.render.engine = 'BLENDER_EEVEE'
    scene.render.resolution_x, scene.render.resolution_y = PREVIEW_SIZE
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    if scene.world:
        scene.world.color = (0.12, 0.12, 0.14)


def build(root):
    from bl_ext.blender_org.mpfb.services import HumanService
    role_dir = asset_root(root)
    parts = discover(role_dir, "outfit") + discover(role_dir, "face")
    broken = ["%s/%s 缺 %s" % (p["kind"], p["variant"], ", ".join(p["missing"]))
              for p in parts if p["missing"]]
    if broken:
        raise RuntimeError("资产三件套不完整: " + "; ".join(broken))
    if not parts:
        raise RuntimeError("%s 下未发现任何 .mhclo" % role_dir)
    log("ASSETS %d 件 (outfit + face): %s"
        % (len(parts), ", ".join("%s/%s" % (p["kind"], p["variant"]) for p in parts)))

    bpy.context.preferences.filepaths.save_version = 0
    clear_scene()
    report = {"generated": time.strftime("%Y-%m-%d %H:%M:%S"),
              "blender": bpy.app.version_string, "spec": SPEC,
              "asset_root": role_dir, "parts": len(parts),
              "groups": [], "errors": []}

    for variant, offset, params in BODIES:
        try:
            before = set(o.as_pointer() for o in bpy.data.objects)
            bm = HumanService.create_human(
                mask_helpers=True, detailed_helpers=True,
                extra_vertex_groups=True, feet_on_ground=True, scale=0.1,
                macro_detail_dict=macro(**params))
            bm.name = "%s__body__%s" % (SPEC, variant)
            if not bm.data.materials:
                fallback_material(bm, "hm08__skin__" + variant, (0.82, 0.66, 0.56))
            rig = HumanService.add_builtin_rig(bm, RIG_NAME, import_weights=True)
            if rig is None:
                raise RuntimeError("add_builtin_rig 返回 None")

            loaded = []
            for part in parts:
                obj, mode, nmat = load_part(part["mhclo"], bm)
                loaded.append({"kind": part["kind"], "variant": part["variant"],
                               "object": obj.name, "verts": len(obj.data.vertices),
                               "materials": nmat, "fallback_mode": mode})

            created = [o for o in bpy.data.objects
                       if o.as_pointer() not in before]
            coll = make_collection("hm08__role__" + variant, created)
            roots = place_group(created, offset)
            rec = {"variant": variant, "collection": coll.name,
                   "offset_x": offset, "body": bm.name,
                   "body_verts": len(bm.data.vertices),
                   "rig": rig.name, "rig_bones": len(rig.data.bones),
                   "objects": len(created), "roots": roots, "parts": loaded}
            report["groups"].append(rec)
            log("GROUP %-12s objects=%d body=%d rig=%s bones=%d parts=%d roots=%s"
                % (variant, rec["objects"], rec["body_verts"], rec["rig"],
                   rec["rig_bones"], len(loaded), roots))
        except Exception as exc:
            report["errors"].append("%s: %r" % (variant, exc))
            log("ERROR %s %r\n%s" % (variant, exc, traceback.format_exc()))

    make_stage()
    scene = bpy.context.scene
    configure_render(scene)

    blend = os.path.join(root, "Assets", "mv", "pro", "lib", "char", "mpfb.blend")
    if report["errors"]:
        raise RuntimeError("有 %d 组失败，拒绝落盘: %s"
                           % (len(report["errors"]), report["errors"]))
    bpy.ops.wm.save_as_mainfile(filepath=blend, check_existing=False)

    preview = os.path.join(log_dir(root), "mpfb_blend_preview.png")
    os.makedirs(os.path.dirname(preview), exist_ok=True)
    scene.render.filepath = preview
    bpy.ops.render.render(write_still=True)

    report["blend"] = blend
    report["blend_bytes"] = os.path.getsize(blend)
    report["engine"] = scene.render.engine
    report["resolution"] = list(PREVIEW_SIZE)
    report["preview"] = preview
    report["preview_bytes"] = os.path.getsize(preview) if os.path.isfile(preview) else 0
    write_report(os.path.join(log_dir(root), "make_mpfb_blend_report.json"), report)
    log("BUILD %s bytes=%d preview=%d B groups=%d errors=%d"
        % (blend, report["blend_bytes"], report["preview_bytes"],
           len(report["groups"]), len(report["errors"])))
    return 0


def verify(root):
    blend = os.path.join(root, "Assets", "mv", "pro", "lib", "char", "mpfb.blend")
    checks = []

    def add(ok, name, detail):
        checks.append({"level": "PASS" if ok else "FAIL",
                       "name": name, "detail": str(detail)})
        log("[%s] %-28s %s" % ("PASS" if ok else "FAIL", name, detail))

    add(os.path.isfile(blend) and os.path.getsize(blend) > 0,
        "blend_exists", "%s (%d B)" % (blend, os.path.getsize(blend)
                                       if os.path.isfile(blend) else 0))
    opened = os.path.normcase(os.path.abspath(bpy.data.filepath)) == \
        os.path.normcase(os.path.abspath(blend))
    add(opened, "opened_independent", bpy.data.filepath)

    colls = sorted(c.name for c in bpy.data.collections
                   if c.name.startswith("%s__role__" % SPEC))
    add(len(colls) == len(BODIES), "role_collections", colls)
    add(any(c.name == "%s__stage" % SPEC for c in bpy.data.collections),
        "stage_collection", "相机/灯/地面")

    groups = []
    for name in colls:
        objs = list(bpy.data.collections[name].objects)
        meshes = [o for o in objs if o.type == 'MESH']
        arms = [o for o in objs if o.type == 'ARMATURE']
        bodies = [o for o in meshes if len(o.data.vertices) == 19158]
        groups.append({"collection": name, "meshes": len(meshes),
                       "armatures": len(arms), "bodies": len(bodies),
                       "bones": len(arms[0].data.bones) if arms else 0,
                       "with_material": sum(1 for o in meshes
                                            if len(o.data.materials) > 0),
                       "rig_x": round(arms[0].location.x, 3) if arms else None})
    add(all(g["bodies"] == 1 for g in groups), "basemesh_per_group",
        [g["bodies"] for g in groups])
    add(all(g["armatures"] == 1 and g["bones"] == 163 for g in groups),
        "rig_per_group", [(g["armatures"], g["bones"]) for g in groups])
    add(all(g["with_material"] == g["meshes"] for g in groups),
        "materials_per_group", [(g["with_material"], g["meshes"]) for g in groups])
    add(len(set(g["rig_x"] for g in groups)) == len(groups),
        "groups_spread_out", [g["rig_x"] for g in groups])

    scene = bpy.context.scene
    add(scene.camera is not None, "scene_camera",
        scene.camera.name if scene.camera else None)
    add(len([o for o in bpy.data.objects if o.type == 'LIGHT']) >= 2,
        "stage_lights", len([o for o in bpy.data.objects if o.type == 'LIGHT']))
    add(scene.render.engine in ('BLENDER_EEVEE', 'BLENDER_EEVEE_NEXT'),
        "render_engine", scene.render.engine)

    bad = [c for c in checks if c["level"] == "FAIL"]
    result = {"generated": time.strftime("%Y-%m-%d %H:%M:%S"),
              "blend": blend, "verdict": "FAIL" if bad else "PASS",
              "counts": {"PASS": len(checks) - len(bad), "FAIL": len(bad)},
              "groups": groups, "checks": checks}
    write_report(os.path.join(log_dir(root), "verify_mpfb_blend_report.json"),
                 result)
    log("VERIFY=%s PASS=%d FAIL=%d" %
        (result["verdict"], result["counts"]["PASS"], result["counts"]["FAIL"]))
    return 1 if bad else 0


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser()
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--build", action="store_true")
    mode.add_argument("--verify", action="store_true")
    args = ap.parse_args(argv)
    if bpy is None:
        log("FATAL 必须在 Blender 内运行")
        return 1
    root = project_root()
    return build(root) if args.build else verify(root)


if __name__ == "__main__":
    sys.exit(main())

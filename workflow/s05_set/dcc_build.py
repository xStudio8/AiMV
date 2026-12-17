# -*- coding: utf-8 -*-
r"""段工程搭建（规范阶段：场景搭建，并行）。（原 blender/pipeline/build.py）

blender5.3 -b --factory-startup --python workflow/s05_set/dcc_build.py -- --shot <i>
主循环（系统 python）：python workflow/s05_set/dcc_build.py
"""
import math
import os
import sys

import bpy
import mathutils

_HERE = os.path.dirname(os.path.abspath(__file__))
_MV_ROOT = _HERE
for _ in range(4):
    if os.path.isfile(os.path.join(_MV_ROOT, "mv_dcc_core.py")):
        break
    _MV_ROOT = os.path.dirname(_MV_ROOT)
if _MV_ROOT not in sys.path:
    sys.path.insert(0, _MV_ROOT)
import mv_dcc_core as core  # noqa: E402
from dcc_blender.lighting import add_three_point, brighten_materials  # noqa: E402

BD = core.BD
SHOTS = core.SHOTS
ENV_ROT = ["rocks.blend", "bushes.blend", "plants.blend",
           "leaves.blend", "branches.blend"]


def log(m):
    core.log("BS2", m)


def link_objects(path):
    return core.load_linked(path)


def build_shot(shot, seg_i):
    sid = shot["shot_id"]
    cuts = shot.get("cuts") or []
    if not cuts:
        log("%s FAIL 无 cuts" % sid)
        return None
    sdir = os.path.join(SHOTS, sid)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene

    linked = link_objects(core.CHAR1)
    env_fp = os.path.join(core.ENV_DIR, ENV_ROT[seg_i % len(ENV_ROT)])
    env_objs = link_objects(env_fp) if os.path.isfile(env_fp) else []

    body = next((o for o in linked if o.type == "MESH"
                 and "Body" in o.name), None)
    if body is None:
        log("%s FAIL 无角色 Body" % sid)
        return None
    col, mult = core.light_palette(shot.get("lighting", ""),
                                   shot.get("energy", 5))
    add_three_point(sc, body)
    for n in ("LGHT_Key", "LGHT_Fill", "LGHT_Rim"):
        o = bpy.data.objects.get(n)
        if o and o.data:
            o.data.color = col
            o.data.energy *= mult
    brighten_materials()

    mw = mathutils.Vector
    bb = [body.matrix_world @ mw(c) for c in body.bound_box]
    cx = (min(b.x for b in bb) + max(b.x for b in bb)) / 2
    cy = (min(b.y for b in bb) + max(b.y for b in bb)) / 2
    cz = (min(b.z for b in bb) + max(b.z for b in bb)) / 2
    h = max(max(b.z for b in bb) - min(b.z for b in bb), 1.0)

    cams = []
    for c in cuts[:6]:
        cn = c["camera"]
        cd = bpy.data.cameras.new(cn)
        cd.lens = {"Wide": 24.0, "Close": 50.0, "Side": 35.0,
                   "High": 35.0}.get(cn.split("_")[-1], 35.0)
        o = bpy.data.objects.new(cn, cd)
        if "High" in cn:
            o.location = (cx, cy - h * 2.0, cz + h * 1.6)
            o.rotation_euler = (1.1, 0, 0)
        elif "Close" in cn:
            o.location = (cx, cy - h * 1.2, cz + h * 0.32)
            o.rotation_euler = (math.pi / 2, 0, 0)
        else:
            o.location = (cx, cy - h * 3.0, cz + h * 0.15)
            o.rotation_euler = (math.pi / 2, 0, 0)
        sc.collection.objects.link(o)
        cams.append((c["frame"], o))
        sc.timeline_markers.new(cn, frame=c["frame"])

    rdir = os.path.join(sdir, "Render")
    os.makedirs(rdir, exist_ok=True)
    previz_ok = 0
    previz_total = min(2, len(cams))
    for i in range(previz_total):
        fr, cam = cams[i]
        sc.camera = cam
        sc.render.engine = "CYCLES"  # EEVEE 大场景原生崩溃（实证）
        sc.cycles.samples = 32
        sc.render.resolution_x, sc.render.resolution_y = 960, 540
        sc.render.image_settings.file_format = "PNG"
        sc.render.filepath = os.path.join(rdir, "previz_f%04d.png" % fr)
        bpy.ops.render.render(write_still=True)
        previz_ok += 1
    os.makedirs(sdir, exist_ok=True)
    out = os.path.join(sdir, sid + ".blend")
    bpy.ops.wm.save_as_mainfile(filepath=out, compress=True)
    log("%s link=%d env=%d cams=%d previz=%d/%d"
        % (sid, len(linked), len(env_objs), len(cams), previz_ok,
           previz_total))
    return True


def _args(argv=None):
    if argv is None:
        args = list(sys.argv)
        return args[args.index("--") + 1:] if "--" in args else []
    args = list(argv)
    return args[args.index("--") + 1:] if "--" in args else args


def _load_plan():
    if not os.path.isfile(core.BD):
        log("FAIL plan 不存在: %s" % core.BD)
        return None
    try:
        plan = core.load_plan()
    except Exception as e:
        log("FAIL load_plan: %r" % e)
        return None
    if not isinstance(plan, dict) or not plan.get("shots"):
        log("FAIL plan 无 shots: %s" % core.BD)
        return None
    return plan


def main(argv=None):
    args = _args(argv)
    plan = _load_plan()
    if plan is None:
        return 1
    shots = plan["shots"]
    if "--shot" in args:
        k = args.index("--shot")
        if k + 1 >= len(args):
            log("FAIL --shot 缺少索引")
            return 1
        try:
            idx = int(args[k + 1])
        except ValueError:
            log("FAIL --shot 非整数: %s" % args[k + 1])
            return 1
        if not 0 <= idx < len(shots):
            log("FAIL --shot 越界: %d (0..%d)" % (idx, len(shots) - 1))
            return 1
        idxs = [idx]
    else:
        idxs = list(range(len(shots)))
    failed = []
    for i in idxs:
        try:
            ok = build_shot(shots[i], i)
        except Exception as e:
            log("SHOT %d FAIL %r" % (i, e))
            ok = False
        if not ok:
            failed.append(i)
    log("SUMMARY shots=%d failed=%d" % (len(idxs), len(failed)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

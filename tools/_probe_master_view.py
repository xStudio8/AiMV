# -*- coding: utf-8 -*-
"""只读探针: 诊断「主文件打开为空」到底空在哪一层。

同时跑源 .blend (正常参照) 与主文件:
  blender.exe -b <file.blend> --python _probe_master_view.py
stdout 只打印精简摘要, 完整 layer_tree 写到同名 .json。
"""
import json
import os
import sys
import time

import bpy

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import mv_log
TAG = os.path.splitext(os.path.basename(bpy.data.filepath))[0]
OUT = mv_log.report_path("_probe_master_view_%s.json" % TAG)


def layer_tree(lc):
    c = lc.collection
    return {
        "name": c.name,
        "exclude": lc.exclude,
        "lc_hide_viewport": lc.hide_viewport,
        "coll_hide_viewport": c.hide_viewport,
        "coll_hide_render": c.hide_render,
        "linked": bool(c.library),
        "n_objects": len(c.objects),
        "children": [layer_tree(ch) for ch in lc.children],
    }


def flat(lc, path=""):
    p = path + "/" + lc.collection.name
    c = lc.collection
    print("[M] layer %-52s exclude=%-5s lc_hide=%-5s coll_hide=%-5s "
          "linked=%-5s n_obj=%d" %
          (p, lc.exclude, lc.hide_viewport, c.hide_viewport,
           bool(c.library), len(c.objects)))
    for ch in lc.children:
        flat(ch, p)


def main():
    sc = bpy.context.scene
    vl = bpy.context.view_layer
    print("[M] ===== %s =====" % TAG)
    print("[M] counts data=%d scene_all=%d view_layer=%d colls=%d libs=%d" %
          (len(bpy.data.objects), len(sc.collection.all_objects),
           len(vl.objects), len(bpy.data.collections),
           len(bpy.data.libraries)))
    tree = layer_tree(vl.layer_collection)
    flat(vl.layer_collection)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump({"file": bpy.data.filepath, "counts": {
            "data": len(bpy.data.objects),
            "scene_all": len(sc.collection.all_objects),
            "view_layer": len(vl.objects)},
            "layer_tree": tree,
            "libraries": [l.filepath for l in bpy.data.libraries],
            "screens": [s.name for s in bpy.data.screens],
            "v3d": [{"screen": s.name,
                     "persp": a.spaces.active.region_3d.view_perspective,
                     "dist": a.spaces.active.region_3d.view_distance,
                     "loc": list(a.spaces.active.region_3d.view_location),
                     "local": a.spaces.active.local_view is not None}
                    for s in bpy.data.screens for a in s.areas
                    if a.type == "VIEW_3D"]},
            f, ensure_ascii=False, indent=2)
    missing = [os.path.basename(l.filepath) for l in bpy.data.libraries
               if not os.path.isfile(bpy.path.abspath(l.filepath))]
    print("[M] libs total=%d missing=%s" %
          (len(bpy.data.libraries), missing))
    print("[M] screens=%d workspaces=%d" %
          (len(bpy.data.screens), len(bpy.data.workspaces)))
    for s in bpy.data.screens:
        if s.name != "Layout":
            continue
        for a in s.areas:
            if a.type == "VIEW_3D":
                sp = a.spaces.active
                r = sp.region_3d
                print("[M] layout_v3d persp=%s dist=%.2f loc=%s local=%s "
                      "shading=%s" %
                      (r.view_perspective, r.view_distance,
                       [round(x, 2) for x in r.view_location],
                       sp.local_view is not None, sp.shading.type))
    print("[M] camera=%s frame=%d" %
          (sc.camera.name if sc.camera else None, sc.frame_current))
    vis = [o.name for o in vl.objects if o.visible_get()]
    print("[M] visible_get=%d sample=%s" % (len(vis), vis[:8]))
    for n in ("Body", "Face", "SourMiku_Rigging", "Camera-相机动画"):
        o = bpy.data.objects.get(n)
        if o is None:
            print("[M] obj %-20s MISSING" % n)
            continue
        print("[M] obj %-20s visible=%-5s linked=%-5s hide_vp=%-5s "
              "hide_render=%-5s loc=%s" %
              (n, o.visible_get(), bool(o.library), o.hide_viewport,
               o.hide_render,
               [round(x, 2) for x in o.matrix_world.translation]))
    for s in bpy.data.screens:
        if s.name != "Layout":
            continue
        for a in s.areas:
            if a.type != "VIEW_3D":
                continue
            sp = a.spaces.active
            r = sp.region_3d
            d = {
                "persp": r.view_perspective,
                "cam_zoom": r.view_camera_zoom,
                "cam_offset": [round(x, 3) for x in r.view_camera_offset],
                "dist": round(r.view_distance, 2),
                "loc": [round(x, 2) for x in r.view_location],
                "rot": [round(x, 3) for x in r.view_rotation],
                "shading": sp.shading.type,
                "overlays": sp.overlay.show_overlays,
                "floor": sp.overlay.show_floor,
                "clip": [round(sp.clip_start, 3), round(sp.clip_end, 1)],
                "local": sp.local_view is not None,
                "lock_cam": sp.lock_camera,
                "cam": sp.camera.name if sp.camera else None,
            }
            print("[V3D] %s" % json.dumps(d, ensure_ascii=False))
    print("[M] json -> %s" % OUT)


main()

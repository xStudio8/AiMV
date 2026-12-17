# -*- coding: utf-8 -*-
"""只读探查 .blend 工程组织：场景 / 集合 / 外链库 / 资产标记 / 序列 / 渲染设置。

用法（必须把目标 .blend 作为 -b 打开，不要在脚本里 open_mainfile）：
  blender.exe --factory-startup -b <file.blend> --python inspect_blend_project.py

输出一行 ``[LAYOUT] {...}`` JSON，不写文件、不改动 blend。
用于对比 BlenderMV 自制工程与 Blender Studio 官方工程的项目组织。
"""
import bpy
import json
import os
import sys
from collections import Counter


def seq_strips(scene):
    ed = scene.sequence_editor
    if ed is None:
        return []
    strips = getattr(ed, "strips", None)
    if strips is None:
        strips = getattr(ed, "sequences", None) or []
    out = []
    for s in list(strips)[:80]:
        out.append({"name": s.name, "type": s.type,
                    "start": getattr(s, "frame_final_start", None),
                    "end": getattr(s, "frame_final_end", None)})
    return out


def scene_info(sc):
    r = sc.render
    return {
        "name": sc.name,
        "frame_range": [sc.frame_start, sc.frame_end],
        "frame_current": sc.frame_current,
        "fps": r.fps,
        "fps_base": r.fps_base,
        "resolution": [r.resolution_x, r.resolution_y, r.resolution_percentage],
        "engine": r.engine,
        "camera": sc.camera.name if sc.camera else None,
        "use_sequencer": r.use_sequencer,
        "use_compositing": r.use_compositing,
        "view_layers": [v.name for v in sc.view_layers],
        "markers": [{"name": m.name, "frame": m.frame,
                     "camera": m.camera.name if m.camera else None}
                    for m in list(sc.timeline_markers)[:40]],
        "strips": seq_strips(sc),
        "world": sc.world.name if sc.world else None,
    }


def collection_tree(scene):
    counts = {"total": 0, "max_depth": 0}
    top = []

    def walk(c, depth):
        counts["total"] += 1
        counts["max_depth"] = max(counts["max_depth"], depth)
        if depth <= 2:
            top.append({"depth": depth, "name": c.name,
                        "objects": len(c.objects), "children": len(c.children)})
        for ch in c.children:
            walk(ch, depth + 1)

    for c in scene.collection.children:
        walk(c, 1)
    counts["top_sample"] = top[:50]
    return counts


def asset_marks():
    out = {}
    for key in ("objects", "materials", "collections", "node_groups",
                "worlds", "actions", "meshes", "armatures"):
        coll = getattr(bpy.data, key, None)
        if coll is None:
            continue
        try:
            n = sum(1 for x in coll if getattr(x, "asset_data", None) is not None)
        except (AttributeError, TypeError):
            n = 0
        if n:
            out[key] = n
    return out


def image_stats():
    packed = external = missing = 0
    for img in list(bpy.data.images)[:200]:
        if img.source == 'FILE':
            if img.packed_file:
                packed += 1
            else:
                external += 1
                p = bpy.path.abspath(img.filepath)
                if p and not os.path.isfile(p):
                    missing += 1
    return {"total": len(bpy.data.images), "packed": packed,
            "external": external, "missing_sampled": missing}


def main():
    path = bpy.data.filepath
    sc = bpy.context.scene
    obj_types = Counter(o.type for o in bpy.data.objects)
    libs = [{"name": l.name, "filepath": l.filepath} for l in bpy.data.libraries]
    info = {
        "file": path,
        "size_mb": round(os.path.getsize(path) / (1 << 20), 2) if os.path.isfile(path) else None,
        "saved_with_blender": list(bpy.data.version),
        "runtime_blender": bpy.app.version_string,
        "unit_scale": bpy.context.scene.unit_settings.scale_length,
        "scenes": [scene_info(s) for s in bpy.data.scenes],
        "scene_names": [s.name for s in bpy.data.scenes],
        "collections": collection_tree(sc),
        "objects_total": len(bpy.data.objects),
        "object_types": dict(obj_types),
        "linked_objects": sum(1 for o in bpy.data.objects if o.library),
        "library_overrides": sum(1 for o in bpy.data.objects
                                 if getattr(o, "override_library", None)),
        "libraries": libs,
        "asset_marks": asset_marks(),
        "counts": {k: len(getattr(bpy.data, k, []))
                   for k in ("meshes", "armatures", "materials", "node_groups",
                             "curves", "cameras", "lights", "actions", "texts",
                             "worlds", "collections", "images", "sounds", "movieclips")},
        "node_group_names": [g.name for g in list(bpy.data.node_groups)[:30]],
        "embedded_texts": [t.name for t in list(bpy.data.texts)[:30]],
        "workspaces": [w.name for w in bpy.data.workspaces],
        "images": image_stats(),
    }
    print("[LAYOUT] " + json.dumps(info, ensure_ascii=False))
    sys.stdout.flush()


main()

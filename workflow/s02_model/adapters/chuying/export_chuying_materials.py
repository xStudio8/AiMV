# -*- coding: utf-8 -*-
"""导出《最初的声音》Blender 材质 -> 贴图映射, 供 UE 侧修正 FBX 材质。

FBX 导入 UE 后 18 个材质实例全部指向同一张 skin-edit, 角色会变成粉白剪影。
本脚本从 .blend 的节点树(含嵌套 node group)里读出每个材质真正的 Image Texture,
输出 material_texture_map.json; UE 侧按材质名把贴图重连到 DiffuseColorMap。

产物: Assets/mv/pro/lib/char/SourMiku/material_texture_map.json
报告: Saved/MV/Log/<YYYYMMDD>/ChuyingMaterialsExport_result.txt

运行:
  blender.exe -b "Assets/mv/最初的声音_5.2.blend" ^
    --python "Scripts/MV/workflow/s02_model/adapters/chuying/export_chuying_materials.py"
"""
import json
import os
import sys
import time

import bpy

_HERE = os.path.dirname(os.path.abspath(__file__))
_SETUP = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(_HERE))))
_ROOT = os.path.dirname(_SETUP)
OUT_DIR = os.path.join(_ROOT, "Assets", "mv", "pro", "lib", "char", "SourMiku")
TEXTURE_DIR = os.path.join(_ROOT, "Assets", "mv", "pro", "lib", "char", "SourMiku", "textures")
LINES = []


def log(msg):
    LINES.append(str(msg))
    print("[MVMAT] %s" % msg)


def image_name(node):
    im = node.image
    if not im:
        return None
    if im.filepath:
        return os.path.basename(bpy.path.abspath(im.filepath))
    return os.path.basename(im.name)


def images_in(tree, depth=0, seen=None):
    """递归收集 node group 里的 TEX_IMAGE, 避免循环引用。"""
    if tree is None or depth > 4:
        return []
    seen = seen if seen is not None else set()
    key = tree.name
    if key in seen:
        return []
    seen.add(key)
    out = []
    for n in tree.nodes:
        if n.type == "TEX_IMAGE":
            nm = image_name(n)
            if nm and nm not in out:
                out.append(nm)
        elif n.type == "GROUP" and getattr(n, "node_tree", None):
            for nm in images_in(n.node_tree, depth + 1, seen):
                if nm not in out:
                    out.append(nm)
    return out


def main():
    data = {
        "generator": "Scripts/MV/workflow/s02_model/adapters/chuying/export_chuying_materials.py",
        "source_blend": bpy.data.filepath,
        "materials": [],
        "mesh_slots": {},
        "texture_files": sorted(
            f for f in os.listdir(TEXTURE_DIR)
            if os.path.isfile(os.path.join(TEXTURE_DIR, f))
            and f.lower().endswith((".png", ".jpg", ".jpeg", ".tga", ".bmp"))),
    }
    for m in bpy.data.materials:
        imgs = images_in(m.node_tree) if m.use_nodes and m.node_tree else []
        data["materials"].append({
            "name": m.name,
            "images": imgs,
            "diffuse_color": [round(float(x), 4) for x in m.diffuse_color],
            "use_nodes": bool(m.use_nodes),
        })
    for mn in ("Body", "Face"):
        o = bpy.data.objects.get(mn)
        if o and o.type == "MESH":
            data["mesh_slots"][mn] = [
                s.material.name if s.material else None for s in o.material_slots]

    os.makedirs(OUT_DIR, exist_ok=True)
    out = os.path.join(OUT_DIR, "material_texture_map.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    log("materials=%d textures=%d" % (len(data["materials"]),
                                      len(data["texture_files"])))
    for m in data["materials"]:
        if m["images"] or any(m["name"] == x for xs in data["mesh_slots"].values()
                              for x in xs if x):
            log("  %-24s %s" % (m["name"], m["images"] or "(no image)"))
    log("-> %s" % out)


try:
    main()
except Exception as e:
    import traceback
    log("ERROR: %r" % e)
    LINES.append(traceback.format_exc())
finally:
    import sys
    if _SETUP not in sys.path:
        sys.path.insert(0, _SETUP)
    import mv_log
    rep = mv_log.report_path("ChuyingMaterialsExport_result.txt")
    with open(rep, "w", encoding="utf-8") as f:
        f.write("\n".join(LINES) + "\n")
    print("[MVMAT] report -> %s" % rep)

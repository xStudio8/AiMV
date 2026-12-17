# -*- coding: utf-8 -*-
"""把 wardrobe 资产库的 outfit_<id>.blend 导出为 CC5 兼容 FBX（服装回传链第 1 段）。

CC5 入库（.ccCloth 库件）需在 CC5 内对 FBX 走一次「创建服装」流程 —— 自动化边界在此，
入库后用桥的 GET /clothes 校验（见 Scripts/MV/vendor/cc5/README.md）。

用法 (Blender 无头):
  blender -b --python export_wardrobe_to_cc.py -- \
      --wardrobe "Assets/mv/pro/lib/char/hm08/outfit" [--id divine_green] [--keep-rig]
输出:
  Assets/CC5/wardrobe/<id>/<id>.fbx
  Assets/CC5/wardrobe/wardrobe_cc_export.json  (回传清单, 供入库后比对)
"""
import argparse
import json
import os
import sys

import bpy

FBX_UE_READY = False  # 服装部件只回传 CC5，import_cc5.py 明确排除 wardrobe 目录


def project_root():
    """按任意 *.uproject 上溯, 不写死工程根盘符/路径。"""
    cur = os.path.abspath(os.path.dirname(__file__))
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
    raise RuntimeError("找不到工程根 (*.uproject); 可显式传 --project")


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--project", default=None)
    p.add_argument("--wardrobe", default=os.path.join("Assets", "mv", "pro", "lib", "char", "hm08", "outfit"))
    p.add_argument("--id", default=None, help="只导某一套; 缺省=全部")
    p.add_argument("--keep-rig", action="store_true", help="FBX 里保留骨架 (默认只导服装 mesh)")
    return p.parse_args(argv)


def export_one(blend_path, out_dir, outfit_id, keep_rig):
    """append outfit_<id>.blend 里全部含 mesh 的 collection 并导出 FBX。"""
    with bpy.data.libraries.load(blend_path, link=False) as (src, _):
        coll_names = list(src.collections)
    if not coll_names:
        return {"error": "no collections in %s" % blend_path}
    # Blender 的 wm.append.directory 需要 "/" 分隔的内部路径, 不能用 os.path.join
    directory = blend_path.replace("\\", "/") + "/Collection"
    for cn in coll_names:
        try:
            bpy.ops.wm.append(directory=directory, filename=cn)
        except Exception as e:
            return {"error": "append %s failed: %s" % (cn, e)}

    new_objs = []
    for cn in coll_names:
        c = bpy.data.collections.get(cn)
        if c:
            new_objs.extend(c.objects)
    keep = [o for o in new_objs
            if o.type == "MESH" or (keep_rig and o.type == "ARMATURE")]
    for o in new_objs:
        if o not in keep:
            bpy.data.objects.remove(o, do_unlink=True)
    if not keep:
        return {"error": "no mesh objects after filter"}

    coll = bpy.data.collections.new("CC_EXPORT_%s" % outfit_id)
    for o in keep:
        for c in list(o.users_collection):
            c.objects.unlink(o)
        coll.objects.link(o)
    bpy.context.scene.collection.children.link(coll)

    os.makedirs(out_dir, exist_ok=True)
    fbx = os.path.join(out_dir, outfit_id + ".fbx")
    bpy.ops.object.select_all(action="DESELECT")
    for o in keep:
        o.select_set(True)
    bpy.context.view_layer.objects.active = keep[0]
    bpy.ops.export_scene.fbx(
        filepath=fbx, use_selection=True,
        object_types={"MESH"} | ({"ARMATURE"} if keep_rig else set()),
        mesh_smooth_type="FACE", add_leaf_bones=False, bake_space_transform=False)
    for o in keep:
        bpy.data.objects.remove(o, do_unlink=True)
    bpy.data.collections.remove(coll)
    return {"fbx": fbx, "bytes": os.path.getsize(fbx), "objects": len(keep)}


def main():
    args = parse_args()
    proj = args.project or project_root()
    wardrobe_root = (args.wardrobe if os.path.isabs(args.wardrobe)
                     else os.path.join(proj, args.wardrobe))
    cc_root = os.path.join(proj, "Assets", "CC5", "wardrobe")

    def blend_path(oid):
        flat = os.path.join(wardrobe_root, "outfit_%s.blend" % oid)
        return flat if os.path.isfile(flat) else os.path.join(
            wardrobe_root, oid, "outfit.blend")

    if args.id:
        ids = [args.id]
    else:
        ids = [f[len("outfit_"):-len(".blend")]
               for f in os.listdir(wardrobe_root)
               if f.startswith("outfit_") and f.endswith(".blend")]
        for d in os.listdir(wardrobe_root):
            q = os.path.join(wardrobe_root, d, "outfit.blend")
            if os.path.isfile(q) and d not in ids:
                ids.append(d)
    results = {}
    for outfit_id in ids:
        blend = blend_path(outfit_id)
        if not os.path.isfile(blend):
            results[outfit_id] = {"error": "outfit.blend missing"}
            continue
        print("[W2C] exporting %s ..." % outfit_id)
        results[outfit_id] = export_one(
            blend, os.path.join(cc_root, outfit_id), outfit_id, args.keep_rig)
        print("[W2C] %s -> %s" % (
            outfit_id, json.dumps(results[outfit_id], ensure_ascii=False)[:160]))

    manifest = os.path.join(cc_root, "wardrobe_cc_export.json")
    os.makedirs(cc_root, exist_ok=True)
    with open(manifest, "w", encoding="utf-8") as f:
        json.dump({"schema": "wardrobe-cc-export/v1", "wardrobe_root": wardrobe_root,
                   "exports": results}, f, ensure_ascii=False, indent=2)
    print("[W2C] manifest: %s" % manifest)


main()

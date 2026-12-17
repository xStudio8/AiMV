# -*- coding: utf-8 -*-
"""
PMX 导入 Blender 后的自动化优化 (无头, 接在 export_mmd_from_blender.py 之前)

目标: 在不破坏 UE/MV 管线契约的前提下, 给导入后的 MMD 模型瘦身:
  · 几何: 重算法线(始终); 仅在无表情 shape key 时做 merge_by_distance / delete_loose / validate
    —— 有 shape key 时跳过顶点数变化的操作, 否则表情动画会损坏
  · 材质: 按 (主贴图路径 + 透明) 去重, 重映射面 material_index 并清掉冗余槽
  · 贴图: 可选, 将 >MAX 的贴图缩放后另存 PNG 并就地重链(默认关)
  · 物理: 可选, 删除 RigidBodyWorld / 刚体 / 关节(MMD 物理 UE 侧不用, 默认关)
  · 清理: 移除 0 顶点占位体 / 空材质槽

红线(绝不破坏):
  · 保留 MMD 原始骨名(管线靠同名骨做标准骨架重定向)
  · 保留表情 morph(shape keys)
  · 不动 armature 骨骼本身

运行(先关闭 GUI Blender; 在已导入 PMX 的 mmd.blend 上跑):
  "D:\\tool\\game\\Blender\\blender.exe" -b "D:\\Unreal\\VirtualStudio\\Assets\\mmd.blend" ^
    --python "D:\\Unreal\\VirtualStudio\\Scripts\\MV\\blender\\optimize_pmx.py" ^
    -- --dry-run            # 先看计划, 不保存
  " ... " -- --save-as "Assets/mmd_optimized.blend"   # 首次建议存副本
  " ... " -- --save          # 原地覆盖 mmd.blend

常用:
  --geometry/--no-geometry          几何清理(默认开)
  --materials/--no-materials        材质去重(默认开)
  --merge-dist F                    顶点合并阈值(默认 0.0001 BU)
  --textures / --no-textures        贴图缩放(默认关)
  --tex-max N                       贴图最长边上限(默认 2048)
  --physics / --no-physics          删除 MMD 物理(默认关)
  --save / --save-as PATH / --dry-run
结果报告: Saved/MV/Log/<YYYYMMDD>/PMDOptimize_result.txt
"""
import argparse
import os
import sys
import traceback

import bpy

# 自举: mmd→adapters→s02_model→workflow→Scripts/MV (5 层 dirname)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))))
from mv_log import report_path  # noqa: E402

CONFIG = {
    "MERGE_DIST": 0.0001,       # BU; MMD 在场景里是米制, 0.0001m=0.1mm, 安全
    "TEX_MAX": 2048,
    "LOG_NAME": "PMDOptimize_result.txt",
}

DETAIL = []
RESULTS = []
LOG_PREFIX = "[PMDOpt]"


def log(msg):
    DETAIL.append(str(msg))
    print("%s %s" % (LOG_PREFIX, msg))


def step(name):
    def deco(fn):
        def wrapped(*a, **kw):
            try:
                r = fn(*a, **kw)
                RESULTS.append((name, True, "OK"))
                return r
            except Exception as e:
                log("STEP FAILED: %s -> %s" % (name, e))
                traceback.print_exc()
                RESULTS.append((name, False, str(e)))
                return None
        return wrapped
    return deco


def mmd_type(obj):
    try:
        return obj.mmd_type
    except Exception:
        return "NONE"


def subtree(root):
    out = [root]
    def walk(o):
        for c in o.children:
            out.append(c)
            walk(c)
    walk(root)
    return out


def find_roots(only=None):
    roots = [o for o in bpy.data.objects if mmd_type(o) == "ROOT"]
    if only:
        roots = [o for o in roots if o.name == only]
    return roots


def model_meshes(root):
    return [o for o in subtree(root)
            if o.type == "MESH" and mmd_type(o) != "PLACEHOLDER"
            and len(o.data.vertices) > 0]


def mat_signature(mat):
    """材质去重签名: 主贴图路径 + 是否透明。"""
    if mat is None:
        return ("__none__",)
    tex = None
    nt = getattr(mat, "node_tree", None)
    if nt:
        for n in nt.nodes:
            if n.type == "TEX_IMAGE" and n.image:
                tex = n.image.filepath
                break
    blend = getattr(mat, "blend_method", "OPAQUE")
    return (os.path.normpath(bpy.path.abspath(tex)) if tex else "",
            bool(blend not in ("OPAQUE",)))


def mesh_edit(mesh, fn):
    prev = bpy.context.view_layer.objects.active
    bpy.context.view_layer.objects.active = mesh
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        fn()
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")
        if prev:
            bpy.context.view_layer.objects.active = prev


@step("geometry")
def phase_geometry(root, meshes, args):
    for m in meshes:
        sk = m.data.shape_keys
        has_morph = sk and len(sk.key_blocks) > 1
        before_v = len(m.data.vertices)
        # 法线始终重算(不改顶点数, 对 morph 安全)
        def _normals():
            bpy.ops.mesh.normals_make_consistent(inside=False)
        mesh_edit(m, _normals)
        if has_morph:
            log("  %s: 跳过顶点合并(含 %d 个 morph), 仅重算法线" % (m.name, len(sk.key_blocks) - 1))
            continue
        if args.geometry:
            def _clean():
                bpy.ops.mesh.merge_by_distance(threshold=args.merge_dist, use_unselected=True)
                bpy.ops.mesh.delete_loose(use_verts=True, use_edges=False, use_faces=False)
            mesh_edit(m, _clean)
            m.data.validate()
        after_v = len(m.data.vertices)
        log("  %s: verts %d -> %d%s" % (m.name, before_v, after_v,
                                        " (morph-safe)" if has_morph else ""))


@step("materials")
def phase_materials(root, meshes, args):
    if not args.materials:
        return
    total_removed = 0
    for m in meshes:
        mats = list(m.data.materials)
        if not mats:
            continue
        sig_to_first = {}
        order = []
        new_index = {}
        for i, mat in enumerate(mats):
            if mat is None:
                new_index[i] = 0
                continue
            sig = mat_signature(mat)
            if sig in sig_to_first:
                new_index[i] = sig_to_first[sig]
            else:
                sig_to_first[sig] = len(order)
                new_index[i] = len(order)
                order.append(mat)
        if not order:
            continue
        for p in m.data.polygons:
            p.material_index = new_index.get(p.material_index, 0)
        removed = len([x for x in mats if x is not None]) - len(order)
        # 重建槽(已去掉 None 与重复材质)
        m.data.materials.clear()
        for mat in order:
            m.data.materials.append(mat)
        # 清理全局未引用材质
        used = set(order)
        for mat in [x for x in bpy.data.materials if x not in used and x.users == 0]:
            try:
                bpy.data.materials.remove(mat, do_unlink=True)
                total_removed += 1
            except Exception:
                pass
        log("  %s: %d 槽 -> %d 槽 (合并 %d 个重复材质)" % (
            m.name, len(mats), len(order), removed))
    log("全局清理未引用材质 %d 个" % total_removed)


@step("textures")
def phase_textures(args):
    if not args.textures:
        return
    done = skipped = 0
    for im in [i for i in bpy.data.images if i.source == "FILE" and i.filepath]:
        w, h = im.size
        if max(w, h) <= args.tex_max:
            skipped += 1
            continue
        try:
            scale = args.tex_max / max(w, h)
            im.scale(int(w * scale), int(h * scale))
            base, _ = os.path.splitext(bpy.path.abspath(im.filepath))
            newp = base + ".png"
            im.file_format = "PNG"
            im.filepath = newp
            im.save()
            done += 1
            log("  贴图缩放 %s %dx%d -> %dx%d" % (
                os.path.basename(base), w, h, im.size[0], im.size[1]))
        except Exception as e:
            log("  WARN 贴图处理失败 %s: %s" % (im.name, e))
    log("贴图: 缩放 %d, 跳过 %d" % (done, skipped))


@step("physics")
def phase_physics(args):
    if not args.physics:
        return
    for sc in bpy.data.scenes:
        if getattr(sc, "rigidbody_world", None):
            sc.rigidbody_world = None
    n = 0
    for o in [x for x in bpy.data.objects if getattr(x, "rigid_body", None)
              or getattr(x, "rigid_body_joint", None)]:
        bpy.data.objects.remove(o, do_unlink=True)
        n += 1
    log("删除 MMD 物理对象 %d 个" % n)


@step("cleanup")
def phase_cleanup(root, meshes, args):
    # 移除 0 顶点占位体(排除 mmd placeholder)
    for o in [x for x in subtree(root)
              if x.type == "MESH" and mmd_type(x) != "ROOT"
              and mmd_type(x) != "PLACEHOLDER"
              and len(x.data.vertices) == 0]:
        name = o.name
        bpy.data.objects.remove(o, do_unlink=True)
        log("  移除 0 顶点占位体: %s" % name)
    # 移除空材质槽
    for m in meshes:
        empties = [i for i, mat in enumerate(m.data.materials) if mat is None]
        if empties:
            for i in reversed(empties):
                m.data.materials.pop(index=i)
            log("  %s: 移除 %d 个空材质槽" % (m.name, len(empties)))


def main():
    argv = sys.argv
    cargs = argv[argv.index("--") + 1:] if "--" in argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--model-root", default=None)
    p.add_argument("--geometry", dest="geometry", action="store_true", default=True)
    p.add_argument("--no-geometry", dest="geometry", action="store_false")
    p.add_argument("--materials", dest="materials", action="store_true", default=True)
    p.add_argument("--no-materials", dest="materials", action="store_false")
    p.add_argument("--merge-dist", type=float, default=CONFIG["MERGE_DIST"])
    p.add_argument("--textures", dest="textures", action="store_true", default=False)
    p.add_argument("--no-textures", dest="textures", action="store_false")
    p.add_argument("--tex-max", type=int, default=CONFIG["TEX_MAX"])
    p.add_argument("--physics", dest="physics", action="store_true", default=False)
    p.add_argument("--no-physics", dest="physics", action="store_false")
    p.add_argument("--save", action="store_true")
    p.add_argument("--save-as", default=None)
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args(cargs)

    log("=" * 60)
    log("PMX optimize start | blend=%s | dry_run=%s" % (bpy.data.filepath, args.dry_run))
    roots = find_roots(args.model_root)
    if not roots:
        log("WARN: 场景无 MMD 模型根(mmd_type=ROOT), 请先在该 blend 中导入 PMX")
        RESULTS.append(("find roots", False, "no MMD ROOT"))
    for root in roots:
        meshes = model_meshes(root)
        log("-" * 60)
        log("model %s | meshes=%d" % (root.name, len(meshes)))
        for m in meshes:
            sk = m.data.shape_keys
            log("  %s: verts=%d tris=%d mats=%d morphs=%d" % (
                m.name, len(m.data.vertices),
                len(m.data.polygons), len(m.data.materials),
                len(sk.key_blocks) - 1 if sk else 0))
        phase_geometry(root, meshes, args)
        phase_materials(root, meshes, args)
        phase_textures(args)
        phase_physics(args)
        phase_cleanup(root, meshes, args)

    log("-" * 60)
    for name, ok, info in RESULTS:
        log("[%s] %s (%s)" % ("OK " if ok else "ERR", name, info))
    bad = [n for n, ok, _ in RESULTS if not ok]
    log("OPTIMIZE %s (%d/%d steps ok)" % (
        "DONE" if not bad else "PARTIAL: %s" % bad,
        len(RESULTS) - len(bad), len(RESULTS)))

    if not args.dry_run and (args.save or args.save_as):
        if args.save_as:
            bpy.ops.wm.save_as_mainfile(filepath=args.save_as)
            log("saved as -> %s" % args.save_as)
        else:
            bpy.ops.wm.save_mainfile()
            log("saved -> %s" % bpy.data.filepath)
    else:
        log("dry-run: 未保存(用 --save / --save-as 落盘)")

    if not args.dry_run:
        try:
            out = report_path(CONFIG["LOG_NAME"])
            with open(out, "w", encoding="utf-8") as f:
                f.write("\n".join(DETAIL))
            log("report -> %s" % out)
        except Exception as e:
            log("WARN: 报告写入失败: %s" % e)
    log("=" * 60)
    if bad:
        sys.exit(1)


main()

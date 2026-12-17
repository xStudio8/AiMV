# -*- coding: utf-8 -*-
"""命令行搭建 wardrobe 资产库，并按 MustardUI 的 outfit pieces 规范登记。

用法:
  blender -b <role_divine_physics.blend> --python build_wardrobe.py -- \
      --save Scripts/MV/_debug/divine_trial/role_wardrobe.blend

产出:
  Assets/mv/pro/lib/char/hm08/outfit/wardrobe_manifest.json   款式清单
  Assets/mv/pro/lib/char/hm08/outfit/outfit_<id>.blend（兼容旧 <id>/outfit.blend）  每套独立资产库（现全部平铺，已平铺的原地覆盖）
  <save>                                                  MustardUI 配置完成的试作主文件

设计:
  Body 上的原装下装是材质分区（槽 3 SourMiku-绿裙 / 槽 7 SourMiku-pants），
  不是独立网格。先把它复制成 Outfit_Original 的一个 piece，再给 Body 加
  常驻 MASK 修改器隐藏这两个材质区域 —— 这样任何一套裙子都不会和原装重叠，
  且 mask 是静态的，不依赖 MustardUI 的 global mask（关掉它以免插件改我的修改器）。
  每个 outfit = 一个 Collection，Collection 里的 MESH = outfit piece。
"""
import argparse
import hashlib
import json
import os
import re
import sys
import time
import traceback

import bmesh
import bpy

MUI_KEY = "bl_ext.blender_org.MustardUI"
ARM_NAME = "SourMiku_Rigging"
BODY_NAME = "Body"
SKIRT_NAME = "Divine_Skirt"
MMD_TEX = "mmd_base_tex"
PHYS_MODS = ("CLOTH", "COLLISION", "SURFACE_DEFORM")
HIDE_MAT_SLOTS = (3, 7)          # SourMiku-绿裙 / SourMiku-pants
MASK_VG = "Wardrobe_KeepNonOriginalSkirt"
MASK_MOD = "Wardrobe_Mask_OriginalSkirt"

OUTFITS = (
    ("original", "原装", "Outfit_Original", "SourMiku-绿裙 / SourMiku-pants"),
    ("divine_green", "Divine 绿裙", "Outfit_Divine_Green", "SourMiku-绿裙"),
    ("divine_sakura", "Divine 樱色", "Outfit_Divine_Sakura", "SourMiku-红"),
)
DEFAULT_OUTFIT = "original"

# MustardUI 配置策略（2026-11-07 全面优化）。逐条对着本机 2026.10.1 源码核实，
# 理由见 Docs/DivineCut换装验证清单.md §6-28；这份表也会写进 wardrobe_manifest.json，
# 由 switch_wardrobe.py / blender_workflow.py 当唯一事实源做校验。
MUI_POLICY = {
    "enable": {
        "outfit_switch_armature_disable": "非活动套装关 ARMATURE（插件原生优化）",
        "outfit_switch_modifiers_disable": "非活动套装关 SUBSURF/SHRINKWRAP/CORRECTIVE_SMOOTH",
        "outfit_switch_shape_keys_disable": "非活动套装 mute shape key/driver（当前衣服无 shape key，预留）",
        "outfits_enable_global_subsurface": "ops_visibility_full 写 SUBSURF 的前置开关",
        "outfits_global_subsurface": "活动套装 SUBSURF 保持开",
        "outfits_update_tag_on_switch": "切换后刷新 depsgraph",
        "outfit_physics_support": "GUI 显示 per-piece Physics 开关",
    },
    "disable": {
        "outfits_enable_global_mask": "常驻 Body MASK 不随 outfits_global_mask 变化；该值被关时 update_obj_masks 会把不关联 piece 的 MASK 关掉，原装下装重现",
        "outfits_enable_global_surfacedeform": "开了会由 outfits_global_options_update 无条件把 SURFACE_DEFORM 设 True，覆盖 --physics-idle",
        "simplify_main_enable": "废弃副本（settings/rig.py:1149 标 Old Simplify enabler）；真开关见 MUI_SIMPLIFY_POLICY",
        "outfit_nude": "Body 原装下装已常驻 MASK，不允许「没有裙子」的状态",
        "model_MustardUI_naming_convention": "默认 True 会按 model_name 前缀截断集合名，Outfit_Original 变空串（只坏 GUI 显示）",
        "outfits_global_surfacedeform": "锁值：防止 global options 把 SURFACE_DEFORM 无条件设 True，覆盖 --physics-idle",
        "outfit_config_subcollections": "脚本遍历 coll.objects；开启后插件改用 all_objects，作用对象会分叉",
    },
    # 期望 True 的「值锁」：这些不是开关，而是被插件/Simplify 回写会破坏链路的值
    "lock_true": {
        "outfits_global_mask": "锁值：Simplify 置 False 后，每次切换的 update_masks 会关掉 Body 常驻 MASK",
    },
}

# Simplify 的真开关在 Armature.MustardUI_SimplifySettings，不在 RigSettings。
# 锁 RigSettings 里同名废弃字段等于没锁：GUI 把真开关打开后，
# tools/simplify.py:395 的 simplify_force_no_physics 会 mute CLOTH/COLLISION。
MUI_SIMPLIFY_POLICY = {
    "simplify_main_enable": "真开关（tools/simplify.py:16），禁止启用 Simplify",
    "simplify_enable": "带 update → 会跑 bpy.ops.mustardui.update_simplify()",
    "simplify_physics": "开启会 mute 物理",
    "simplify_force_no_physics": "开启会全局关物理（tools/simplify.py:395）",
}

REPORT = {"generated": time.strftime("%Y-%m-%d %H:%M:%S")}


def log(tag, msg):
    print("[WARD] %-12s %s" % (tag, msg), flush=True)


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--save", default=None)
    p.add_argument("--wardrobe", default=None)
    p.add_argument("--default", default=DEFAULT_OUTFIT)
    p.add_argument("--no-assets", action="store_true",
                   help="不导出每套独立 outfit.blend")
    p.add_argument("--no-enable-mui", action="store_true",
                   help="不把 MustardUI 写入用户偏好（GUI 里仍可手动启用）")
    return p.parse_args(argv)


def project_root():
    """按 .uproject 上溯定位工程根，不依赖目录名里含 VirtualStudio。

    旧实现从 bpy.data.filepath 里截 "VirtualStudio" 子串：工程搬到别的盘符
    或改名后静默退回 cwd，manifest 里的相对路径会全拼错。
    """
    cands = []
    if os.environ.get("MV_PROJECT_ROOT"):
        cands.append(os.environ["MV_PROJECT_ROOT"])
    if bpy.data.filepath:
        cands.append(os.path.dirname(os.path.abspath(bpy.data.filepath)))
    cands.append(os.path.dirname(os.path.abspath(__file__)))
    for start in cands:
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
    raise RuntimeError("找不到工程根（*.uproject）；可设 MV_PROJECT_ROOT")


def enable_mustardui(write_prefs):
    import addon_utils
    addons = bpy.context.preferences.addons
    if MUI_KEY not in addons.keys():
        mod = addon_utils.enable(MUI_KEY, default_set=True, persistent=True)
        if mod is None:
            raise RuntimeError("MustardUI 启用失败")
        log("MUI", "进程内启用成功")
    else:
        log("MUI", "已启用")
    if write_prefs:
        bpy.ops.wm.save_userpref()
        log("MUI", "已写入 userpref（GUI 可见面板）")
    if not hasattr(bpy.data.objects[ARM_NAME].data, "MustardUI_RigSettings"):
        raise RuntimeError("MustardUI_RigSettings 未注册，配置无法写入")


def relink(obj, coll):
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    coll.objects.link(obj)


def new_collection(name, parent):
    coll = bpy.data.collections.get(name) or bpy.data.collections.new(name)
    if parent.children.get(coll.name) is None:
        parent.children.link(coll)
    return coll


def split_original_skirt(body, coll):
    """复制 Body 后只保留原装下装的面，作为 Outfit_Original 的 piece。"""
    dup = body.copy()
    dup.data = body.data.copy()
    dup.name = "Original_Skirt"
    dup.data.name = "Original_Skirt_Mesh"
    coll.objects.link(dup)
    bm = bmesh.new()
    bm.from_mesh(dup.data)
    drop = [f for f in bm.faces if f.material_index not in HIDE_MAT_SLOTS]
    bmesh.ops.delete(bm, geom=drop, context='FACES')
    bm.to_mesh(dup.data)
    bm.free()
    dup.data.update()
    # Body 有 10 个材质槽，复制后只有 3/7 还有面。把其余槽置空即可：
    # 不能 clear() 再 append()，那会把所有面的 material_index clamp 成 0，
    # 导致裤子面错误地显示成裙子材质。
    used = {p.material_index for p in dup.data.polygons}
    freed = 0
    for i in range(len(dup.data.materials)):
        if i not in used and dup.data.materials[i] is not None:
            dup.data.materials[i] = None
            freed += 1
    log("SLOTS", "%s 置空 %d 个未使用材质槽，保留索引 %s" %
        (dup.name, freed, sorted(used)))
    for m in list(dup.modifiers):
        if m.type != 'ARMATURE':
            dup.modifiers.remove(m)
    log("SPLIT", "%s verts=%d faces=%d mods=%s" %
        (dup.name, len(dup.data.vertices), len(dup.data.polygons),
         [m.type for m in dup.modifiers]))
    return dup


def add_body_mask(body):
    """常驻隐藏 Body 上原装下装区域；顶点组里放「要保留」的顶点。"""
    hidden = set()
    for poly in body.data.polygons:
        if poly.material_index in HIDE_MAT_SLOTS:
            hidden.update(poly.vertices)
    keep = [v.index for v in body.data.vertices if v.index not in hidden]
    vg = body.vertex_groups.get(MASK_VG) or body.vertex_groups.new(name=MASK_VG)
    vg.add(keep, 1.0, 'REPLACE')
    old = body.modifiers.get(MASK_MOD)
    if old:
        body.modifiers.remove(old)
    mod = body.modifiers.new(MASK_MOD, 'MASK')
    mod.vertex_group = vg.name
    mod.invert_vertex_group = False
    mod.show_viewport = True
    mod.show_render = True
    log("MASK", "隐藏 %d 顶点 / 保留 %d 顶点，Mask=%s" %
        (len(hidden), len(keep), mod.name))
    return {"masked_vertices": len(hidden), "kept_vertices": len(keep),
            "vertex_group": vg.name, "modifier": mod.name}


def skin_to_armature(obj, body, arm_obj):
    """用 KDTree 最近邻把 Body 的骨骼权重写到独立服装网格，再加 ARMATURE。"""
    import bmesh
    from mathutils.kdtree import KDTree
    bone_names = set(b.name for b in arm_obj.data.bones)
    src = {g.index: g.name for g in body.vertex_groups
           if g.name in bone_names}
    if not src:
        raise RuntimeError("Body 上没有匹配骨架的顶点组")
    for g in list(obj.vertex_groups):
        obj.vertex_groups.remove(g)
    idx_map = {}
    for si, name in sorted(src.items()):
        idx_map[si] = obj.vertex_groups.new(name=name).index
    bv = body.data.vertices
    kd = KDTree(len(bv))
    for i, v in enumerate(bv):
        kd.insert(v.co, i)
    kd.balance()
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    dl = bm.verts.layers.deform.verify()
    written = 0
    for v in bm.verts:
        _, bi, _ = kd.find(v.co)
        for g in bv[bi].groups:
            di = idx_map.get(g.group)
            if di is not None and g.weight > 0:
                v[dl][di] = g.weight
                written += 1
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    am = obj.modifiers.new("Armature", 'ARMATURE')
    am.object = arm_obj
    return {"groups": len(idx_map), "assignments": written}


def make_sakura(green, coll, body, arm_obj):
    """第二套 Divine 裙子：复制网格换材质，去掉布料/缓存避免共享 point_cache。"""
    sak = green.copy()
    sak.data = green.data.copy()
    sak.name = "Divine_Skirt_Sakura"
    sak.data.name = "Divine_Skirt_Sakura_Mesh"
    coll.objects.link(sak)
    mat = bpy.data.materials.get("SourMiku-红")
    if mat is None:
        raise RuntimeError("找不到材质 SourMiku-红")
    if sak.data.materials:
        sak.data.materials[0] = mat
    for m in list(sak.modifiers):
        if m.type in ("CLOTH", "COLLISION", "SURFACE_DEFORM",
                      "SHRINKWRAP", "CORRECTIVE_SMOOTH"):
            sak.modifiers.remove(m)
    skin = skin_to_armature(sak, body, arm_obj)
    log("SAKURA", "%s mat=%s mods=%s skin=%s" %
        (sak.name, mat.name, [m.type for m in sak.modifiers], skin))
    return sak


def configure_mustardui(colls, default_id):
    arm_obj = bpy.data.objects[ARM_NAME]
    arm = arm_obj.data
    rs = arm.MustardUI_RigSettings
    rs.model_name = "初音未来 / Chuying"
    rs.model_body = bpy.data.objects[BODY_NAME]
    rs.model_armature_object = arm_obj
    rs.model_mustardui_version = (2026, 10, 1)
    # 配置策略：能用插件原生自动化的全开，有实测冲突的明确关掉。
    # 逐项理由见 MUI_POLICY / Docs/DivineCut换装验证清单.md §6-28。
    applied, written, missing = [], 0, []
    for group in ("enable", "disable", "lock_true"):
        for key in MUI_POLICY[group]:
            if not hasattr(rs, key):
                missing.append("RigSettings." + key)
                continue
            setattr(rs, key, group != "disable")
            written += 1
            applied.append("RigSettings." + key)
    sim = getattr(arm, "MustardUI_SimplifySettings", None)
    for key in MUI_SIMPLIFY_POLICY:
        if sim is None or not hasattr(sim, key):
            missing.append("SimplifySettings." + key)
            continue
        # simplify_enable 带 update → 后台无 GUI context 时
        # bpy.ops.mustardui.update_simplify.poll() 会失败并打印 traceback。
        # 默认已是 False 就别写，既免噪声也免触发插件全局回写。
        if getattr(sim, key):
            setattr(sim, key, False)
            written += 1
        applied.append("SimplifySettings." + key)
    for key in missing:
        log("MUI.WARN", "插件版本无此属性，跳过: %s" % key)
    log("MUI", "policy 覆盖 %d 项 (rig=%d simplify=%d)，实际写入 %d，缺失 %d" %
        (len(applied), sum(len(v) for v in MUI_POLICY.values()),
         len(MUI_SIMPLIFY_POLICY), written, len(missing)))
    rs.outfits_collections.clear()
    for coll in colls:
        item = rs.outfits_collections.add()
        item.collection = coll
    # per-piece Physics 开关必须和实际修改器一致：非活动套装设 False
    # （update_physics 会写 CLOTH/SOFT_BODY 与 obj.collision.use），
    # 活动套装设 True。以前无条件设 True，面板显示 ON 但非活动套装
    # 实际被 --physics-idle 关掉，GUI 与脚本两边状态对不上。
    for oid, _, cname, _ in OUTFITS:
        coll = bpy.data.collections[cname]
        active = (oid == default_id)
        for ob in coll.objects:
            if ob.type != 'MESH':
                continue
            phys_mods = [m for m in ob.modifiers
                         if m.type in ('CLOTH', 'SURFACE_DEFORM', 'COLLISION')]
            if not phys_mods:
                continue
            try:
                ob.MustardUI_OutfitSettings.physics = active
            except Exception as e:
                log("MUI.WARN", "%s physics 标记跳过: %s" % (ob.name, e))
            # update_physics 只写 CLOTH / obj.collision.use；SURFACE_DEFORM
            # 和 COLLISION 修改器的 show_viewport 要显式同步，否则产物里
            # 面板显示 Physics=OFF，这两个修改器却仍 show_viewport=True。
            for m in phys_mods:
                m.show_viewport = active
                m.show_render = active
    arm.MustardUI_enable = True
    arm.MustardUI_created = True
    settings = bpy.context.scene.MustardUI_Settings
    settings.viewport_model_selection = False
    # Direct Panel Mode 必须显式指定 armature data。少了这一行，
    # mustardui_active_object() 返回 False，outfit_visibility 直接 CANCELLED，
    # 于是面板里切 outfits_list 界面变了但模型完全不动。
    settings.panel_model_selection_armature = arm
    for oid, _, cname, _ in OUTFITS:
        coll = bpy.data.collections[cname]
        active = (oid == default_id)
        coll.hide_viewport = not active
        coll.hide_render = not active
    # enum identifier 就是 collection 名；设不上会退回 'Nude'（什么都不显示）
    default_cname = next(c for oid, _, c, _ in OUTFITS if oid == default_id)
    try:
        rs.outfits_list = default_cname
        log("MUI", "outfits_list=%s" % rs.outfits_list)
    except Exception as e:
        log("MUI.WARN", "outfits_list 设值跳过: %s" % e)
    log("MUI", "created=True enable=True outfits=%d default=%s" %
        (len(rs.outfits_collections), default_id))
    return {"outfits": [x.collection.name for x in rs.outfits_collections],
            "created": bool(arm.MustardUI_created),
            "enable": bool(arm.MustardUI_enable),
            "default": default_id,
            "policy_applied": applied,
            "policy_missing": missing}


def export_assets(root, colls):
    """把每套 collection 写成独立 .blend，供装配层 link。

    临时副本清掉 parent 与所有修改器，避免把 Body / 骨架 / 布料缓存一起带进库。
    """
    made = []
    for oid, _, cname, _ in OUTFITS:
        coll = bpy.data.collections[cname]
        # 已平铺的套装原地覆盖，避免重跑又生成一份 <id>/outfit.blend 副本
        flat = os.path.join(root, "outfit_%s.blend" % oid)
        if os.path.isfile(flat):
            path = flat
        else:
            d = os.path.join(root, oid)
            os.makedirs(d, exist_ok=True)
            path = os.path.join(d, "outfit.blend")
        # 用正式名字：装配层 link 时会按这个 collection 名取衣服
        tmp_coll = bpy.data.collections.new("Wardrobe_%s" % oid)
        bpy.context.scene.collection.children.link(tmp_coll)
        tmps = []
        saved_names = []
        for ob in coll.objects:
            if ob.type != 'MESH':
                continue
            # 临时挪开主对象/main mesh 的名字，否则副本会被 Blender 自动
            # 加上 .001 后缀，资产库里就会出现 Original_Skirt.001 这类名字。
            obj_name, data_name = ob.name, ob.data.name
            ob.name = "__MAIN__" + obj_name
            ob.data.name = "__MAIN__" + data_name
            saved_names.append((ob, obj_name, ob.data, data_name))
            t = ob.copy()
            t.data = ob.data.copy()
            t.name = obj_name
            t.data.name = "%s_Mesh" % obj_name
            t.parent = None
            for m in list(t.modifiers):
                t.modifiers.remove(m)
            tmp_coll.objects.link(t)
            tmps.append(t)
        bpy.data.libraries.write(path, {tmp_coll}, fake_user=True)
        # 必须先释放临时副本占用的名字；否则恢复原名时 Blender 会给主对象
        # 加 .001 后缀（实测产物里出现过 Original_Skirt.001）。
        for t in tmps:
            md = t.data
            bpy.data.objects.remove(t, do_unlink=True)
            if md.users == 0:
                bpy.data.meshes.remove(md)
        for ob, obj_name, data, data_name in saved_names:
            ob.name = obj_name
            data.name = data_name
        bpy.context.scene.collection.children.unlink(tmp_coll)
        bpy.data.collections.remove(tmp_coll)
        made.append({"id": oid, "library": path,
                     "pieces": [o.name for o in coll.objects],
                     "bytes": os.path.getsize(path) if os.path.isfile(path) else -1})
        log("ASSET", "%s -> %s (%d pieces)" % (oid, path, len(tmps)))
    return made


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def project_relative(path, root):
    """工程根相对路径，仅用于迁移校验；.blend 内仍保留绝对路径。"""
    try:
        return os.path.relpath(path, root).replace("\\", "/")
    except ValueError:
        return None


def preset_snapshot(root):
    """记录构建这一刻的换色 preset 与全部 mmd_base_tex 贴图哈希。

    wardrobe 的 outfit.blend 是某一套配色的静态快照。之后若跑了
    apply_chuying_outfit.py 换 preset 却没重建 wardrobe，装配层会把
    新贴图配到旧几何/旧材质上。switch_wardrobe.py 用这里的 sha256
    和当前 .blend 的贴图比对，把脱节显式报出来。
    """
    base = os.path.join(root, "Assets", "mv", "pro", "lib", "char", "SourMiku")
    textures = []
    found = set()
    for mat in sorted(bpy.data.materials, key=lambda m: m.name):
        if not (mat.use_nodes and mat.node_tree):
            continue
        tex = mat.node_tree.nodes.get(MMD_TEX)
        if tex is None or tex.type != 'TEX_IMAGE' or tex.image is None:
            continue
        img = tex.image
        ap = ""
        if img.filepath:
            ap = os.path.normpath(
                bpy.path.abspath(img.filepath, library=img.library))
        exists = bool(ap) and os.path.isfile(ap)
        rel = project_relative(ap, root) if ap else None
        # 相对路径优先：绝对路径的构建机前缀里若含 outfit_xxx 目录，
        # 会多检出一个 preset，导致 name=None 或跨目录误报。
        for hit in re.finditer(r"outfit_([A-Za-z0-9_\-]+)",
                               (rel or ap).replace("\\", "/")):
            found.add(hit.group(1).lower())
        textures.append({
            "material": mat.name,
            "image": img.name,
            "absolute": ap,
            "project_relative": rel,
            "sha256": sha256_file(ap) if exists else None,
            "bytes": os.path.getsize(ap) if exists else None,
            "exists": exists,
        })
    env = os.environ.get("MV_OUTFIT_PRESET", "").strip().lower()
    name = env or (next(iter(found)) if len(found) == 1 else None)
    recolor = (os.path.join(base, "outfit_" + name, "recolor_map.json")
               if name else None)
    return {
        "name": name,
        "source": "env" if env else "inferred",
        "detected_from_textures": sorted(found),
        "recolor_map": recolor,
        "recolor_map_relative": (project_relative(recolor, root)
                                 if recolor else None),
        "recolor_map_exists": bool(recolor and os.path.isfile(recolor)),
        "textures": textures,
        "unresolved": [t["material"] for t in textures if not t["exists"]],
        "note": "换 preset 后必须重建 wardrobe；switch_wardrobe.py 用 sha256 校验",
    }


def outfit_runtime_info(cname):
    """把每套 piece 的实际材质与物理修改器写进清单，供装配层判断开销。"""
    coll = bpy.data.collections[cname]
    pieces = []
    for o in coll.objects:
        if o.type != 'MESH':
            continue
        phys = []
        for m in o.modifiers:
            if m.type not in PHYS_MODS:
                continue
            rec = {"name": m.name, "type": m.type}
            if m.type == 'CLOTH':
                rec["is_baked"] = bool(m.point_cache.is_baked)
                rec["frame_range"] = [m.point_cache.frame_start,
                                      m.point_cache.frame_end]
            elif m.type == 'SURFACE_DEFORM':
                rec["is_bound"] = bool(m.is_bound)
            phys.append(rec)
        pieces.append({
            "name": o.name,
            "verts": len(o.data.vertices),
            "materials": [x.name if x else None for x in o.data.materials],
            "physics_modifiers": phys,
        })
    return pieces


def write_manifest(root, assets, mask_info, default_id, project=None):
    # root 是 wardrobe 目录；preset 贴图 / recolor_map 要按工程根解析，
    # 否则会拼出 wardrobe/Assets/... 这种不存在的路径。
    project = project or project_root()
    outfits = []
    for oid, name, cname, mat in OUTFITS:
        a = next((x for x in assets if x["id"] == oid), None)
        runtime = outfit_runtime_info(cname)
        outfits.append({
            "id": oid, "name": name, "collection": cname, "material": mat,
            "library": a["library"] if a else None,
            "library_relative": (project_relative(a["library"], project)
                                 if a and a["library"] else None),
            "library_collection": "Wardrobe_%s" % oid,
            "pieces": a["pieces"] if a else [p["name"] for p in runtime],
            "runtime": runtime,
            "has_physics": any(p["physics_modifiers"] for p in runtime),
        })
    data = {
        "version": 4,
        "generated": REPORT["generated"],
        "character": "初音",
        "skeleton": ARM_NAME,
        "body_mesh": BODY_NAME,
        "default_outfit": default_id,
        "body_mask": {
            "hidden_material_slots": list(HIDE_MAT_SLOTS),
            "hidden_materials": ["SourMiku-绿裙", "SourMiku-pants"],
            "vertex_group": mask_info["vertex_group"],
            "modifier": mask_info["modifier"],
            "note": "常驻隐藏原装下装，避免与任意一套裙子重叠",
        },
        "mustardui": {
            "extension": MUI_KEY,
            "config_datablock": "Armature.MustardUI_RigSettings",
            "outfit_unit": "Collection（名字含 Outfit）",
            "piece_unit": "Collection 内的 MESH 对象",
            "global_mask": False,
            # 决策表是 switch_wardrobe.py / blender_workflow.py 的唯一事实源
            "policy": {
                key: {"enabled": group != "disable", "group": group,
                      "reason": reason}
                for group in ("enable", "disable", "lock_true")
                for key, reason in MUI_POLICY[group].items()
            },
            "simplify_policy": {
                key: {"enabled": False, "reason": reason}
                for key, reason in MUI_SIMPLIFY_POLICY.items()
            },
            "quick_setup": "不可用：MustardUI_created=True 时 poll 返回 False；"
                           "且 quick_setup 会设 outfits_list='Nude' 并跑 "
                           "armature_smartcheck(reset_current_collections=True)",
            "physics_items": "保持 0：physics/ops_add.py 拒绝 Outfits 集合内对象",
        },
        "physics_idle": {
            "policy": "on",
            "modifier_types": list(PHYS_MODS),
            "body_collision": "always_on（Body 不属于任何 outfit）",
            "note": "MustardUI 的 outfit_switch_* 不处理物理修改器，"
                    "由 switch_wardrobe.py 关闭非活动套装",
        },
        "preset": preset_snapshot(project),
        "outfits": outfits,
    }
    path = os.path.join(root, "wardrobe_manifest.json")
    os.makedirs(root, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    log("MANIFEST", "v%s preset=%s textures=%d unresolved=%d" %
        (data["version"], data["preset"]["name"],
         len(data["preset"]["textures"]), len(data["preset"]["unresolved"])))
    log("MANIFEST", path)
    return path


def fix_viewport():
    """SOLID + TEXTURE 是唯一能显示贴图且可持久化的视口方案。"""
    n = 0
    for scr in bpy.data.screens:
        for area in scr.areas:
            if area.type != 'VIEW_3D':
                continue
            sp = area.spaces.active
            sp.shading.type = 'SOLID'
            sp.shading.color_type = 'TEXTURE'
            sp.overlay.show_overlays = True
            n += 1
    log("VIEW", "SOLID/TEXTURE 应用于 %d 个 3D 视口" % n)


def main():
    args = parse_args()
    root = project_root()
    wardrobe = (os.path.abspath(args.wardrobe) if args.wardrobe
                else os.path.join(root, "Assets", "mv", "pro", "lib", "char", "hm08", "outfit"))
    out = (os.path.abspath(args.save) if args.save
           else os.path.join(root, "Scripts", "MV", "_debug", "divine_trial",
                             "role_wardrobe.blend"))
    log("START", "source=%s" % bpy.data.filepath)
    REPORT["source"] = bpy.data.filepath
    REPORT["wardrobe_root"] = wardrobe
    try:
        if bpy.data.collections.get("Wardrobe") is not None:
            raise RuntimeError(
                "输入文件里已存在 Wardrobe collection（可能在重跑）。"
                "请用干净的 role_divine_physics.blend 作为输入")
        enable_mustardui(not args.no_enable_mui)
        body = bpy.data.objects[BODY_NAME]
        green = bpy.data.objects[SKIRT_NAME]
        parent = (bpy.data.collections.get("Wardrobe")
                  or bpy.data.collections.new("Wardrobe"))
        if not any(parent.name == c.name for c in bpy.context.scene.collection.children):
            bpy.context.scene.collection.children.link(parent)

        colls = []
        for oid, _, cname, _ in OUTFITS:
            colls.append(new_collection(cname, parent))

        orig = split_original_skirt(body, colls[0])
        relink(green, colls[1])
        green.data.name = "Divine_Skirt_Mesh"   # 插件原名 Circle.004
        make_sakura(green, colls[2], body, bpy.data.objects[ARM_NAME])
        mask_info = add_body_mask(body)
        mui_info = configure_mustardui(colls, args.default)
        assets = [] if args.no_assets else export_assets(wardrobe, colls)
        manifest = write_manifest(wardrobe, assets, mask_info, args.default,
                                 project=root)
        fix_viewport()

        bpy.context.preferences.filepaths.save_version = 0
        bpy.ops.wm.save_as_mainfile(filepath=out, check_existing=False)
        log("SAVE", "%s (%d bytes)" %
            (out, os.path.getsize(out) if os.path.isfile(out) else -1))
        missing = mui_info.get("policy_missing") or []
        if missing:
            log("MUI.WARN", "策略属性缺失 %d 项，doctor 会判 FAIL: %s" %
                (len(missing), missing))
        REPORT.update({"verdict": "SUCCESS", "warnings": missing,
                       "output": out, "manifest": manifest, "assets": assets,
                       "mask": mask_info, "mustardui": mui_info,
                       "original_skirt": {"name": orig.name,
                                          "verts": len(orig.data.vertices),
                                          "faces": len(orig.data.polygons)}})
    except Exception:
        REPORT["verdict"] = "FAILED"
        REPORT["traceback"] = traceback.format_exc()
        log("FATAL", REPORT["traceback"].replace("\n", " | "))

    d = os.path.join(root, "Scripts", "MV", "..", "..", "Saved", "MV", "Log",
                     time.strftime("%Y%m%d"), "s02_model")
    try:
        os.makedirs(d, exist_ok=True)
        stamp = "%s_%03d" % (time.strftime("%H%M%S"),
                             int(round(time.time() * 1000)) % 1000)
        p = os.path.join(d, "Wardrobe_%s.json" % stamp)
        with open(p, "w", encoding="utf-8") as f:
            json.dump(REPORT, f, ensure_ascii=False, indent=2)
        log("REPORT", p)
    except Exception as e:
        REPORT["report_write"] = "FAILED: %r" % e
        log("REPORT.FAIL", str(e))


main()

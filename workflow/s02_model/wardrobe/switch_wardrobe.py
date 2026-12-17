# -*- coding: utf-8 -*-
"""命令行切换 / 校验 wardrobe outfit（不依赖 GUI），并产出换装状态契约。

用法:
  blender -b <role_wardrobe.blend> --python switch_wardrobe.py -- --outfit divine_sakura
  blender -b <role_wardrobe.blend> --python switch_wardrobe.py -- --outfit original --save <out.blend>

默认在 Assets/mv/pro/lib/char/hm08/outfit/wardrobe_state.json 写一份状态快照
（--no-state 关闭），供 Master.blend 装配层 / FBX 导出 / UE 链路消费：
active_outfit、可见 pieces、preset 与贴图哈希、物理修改器、MustardUI 原生
切换是否生效、资产库 link 信息。
只读模式（不传 --outfit）：不改 .blend，只做验收与状态输出。
"""
import argparse
import hashlib
import json
import os
import re
import sys
import time

import bpy

ARM_NAME = "SourMiku_Rigging"
BODY_NAME = "Body"
PHYS_MODS = ("CLOTH", "COLLISION", "SURFACE_DEFORM")
MMD_TEX = "mmd_base_tex"

# 独立白名单：不能只按清单里的键遍历，否则清单被删一项时 expected 同步变少，
# policy_match 仍为 True。这里固化契约，和 build_wardrobe.py 的 MUI_POLICY
# 做双向集合差。
MUI_POLICY_KEYS = (
    "outfit_switch_armature_disable", "outfit_switch_modifiers_disable",
    "outfit_switch_shape_keys_disable", "outfits_enable_global_subsurface",
    "outfits_global_subsurface", "outfits_update_tag_on_switch",
    "outfit_physics_support", "outfits_enable_global_mask",
    "outfits_enable_global_surfacedeform", "simplify_main_enable",
    "outfit_nude", "model_MustardUI_naming_convention",
    "outfits_global_surfacedeform", "outfit_config_subcollections",
    "outfits_global_mask",
)
MUI_SIMPLIFY_KEYS = (
    "simplify_main_enable", "simplify_enable",
    "simplify_physics", "simplify_force_no_physics",
)


def log(tag, msg):
    print("[SW] %-10s %s" % (tag, msg), flush=True)


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--outfit", default=None,
                   help="outfit id 或 collection 名；不传则只读校验")
    p.add_argument("--save", default=None)
    p.add_argument("--check-assets", action="store_true",
                   help="校验各套独立 outfit.blend 能否被 link 加载")
    p.add_argument("--state-json", default=None,
                   help="状态 JSON 路径（默认 Assets/mv/pro/lib/char/hm08/outfit/wardrobe_state.json）")
    p.add_argument("--no-state", action="store_true", help="不写状态 JSON")
    p.add_argument("--preset", default=None,
                   help="声明当前换色 preset；不传则从 MV_OUTFIT_PRESET / 贴图路径推断")
    p.add_argument("--physics-idle", choices=("on", "restore", "keep"),
                   default="on", help="切换后非活动套装物理修改器策略：on=关，"
                   "restore=全开，keep=不动（默认 on）")
    p.add_argument("--check-cloth", action="store_true",
                   help="评估可见套装布料在 60↔75 帧的形变，验证缓存仍生效")
    return p.parse_args(argv)


def project_root():
    """按 .uproject 上溯定位工程根，不依赖目录名里含 VirtualStudio。"""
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


def manifest():
    p = os.path.join(project_root(), "Assets", "mv", "pro", "lib", "char",
                     "hm08", "outfit", "wardrobe_manifest.json")
    if not os.path.isfile(p):
        return None
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


def resolve(target, entries):
    t = target.lower()
    for oid, cname in entries:
        if t in (oid.lower(), cname.lower(),
                 cname.lower().replace("outfit_", "")):
            return cname
    raise RuntimeError("未知 outfit %r；可选: %s" %
                       (target, [x[0] for x in entries]))


def dump(arm, entries):
    rs = arm.MustardUI_RigSettings
    log("CFG", "created=%s enable=%s model=%s" %
        (arm.MustardUI_created, arm.MustardUI_enable, rs.model_name))
    try:
        log("CFG", "outfits_list=%s" % rs.outfits_list)
    except Exception as e:
        log("CFG.WARN", "outfits_list 读取失败: %s" % e)
    for _, cname in entries:
        c = bpy.data.collections[cname]
        pieces = [o.name for o in c.objects if o.type == 'MESH']
        log("OUTFIT", "%-24s hide_viewport=%-5s hide_render=%-5s pieces=%s" %
            (cname, c.hide_viewport, c.hide_render, pieces))
    body = bpy.data.objects[BODY_NAME]
    mask = next((m for m in body.modifiers if m.type == 'MASK'), None)
    log("BODY", "mask=%s vg=%s show=%s" %
        (mask.name if mask else None,
         mask.vertex_group if mask else None,
         mask.show_viewport if mask else None))
    vis = [o.name for o in bpy.context.scene.objects
           if o.type == 'MESH' and o.visible_get(view_layer=bpy.context.view_layer)
           and o.name != BODY_NAME and "Collider" not in o.name
           and not o.name.startswith("Proxy-")]
    log("VISIBLE", "可见非角色网格 = %s" % vis[:12])
    return vis


def check_assets(m):
    root = wardrobe_dir(project_root())
    ids = ([o["id"] for o in m["outfits"]] if m
           else ["original", "divine_green", "divine_sakura"])
    for oid in ids:
        p = asset_path(root, oid, m)
        if not os.path.isfile(p):
            log("ASSET.WARN", "缺失 %s" % p)
            continue
        with bpy.data.libraries.load(p) as (src, dst):
            # 只读目录：不给 dst 赋值，避免把库里的材质/网格真的 link 进
            # 当前工程。实测真加载会产生 SourMiku-绿裙.001 这类游离重复
            # 材质，既让贴图哈希快照误报「preset 脱节」，又可能被 --save
            # 写进 .blend。校验只需要 collection / mesh 名字。
            colls = list(src.collections)
            meshes = list(src.meshes)
        log("ASSET", "%-14s %7d B  collections=%s meshes=%s" %
            (oid, os.path.getsize(p), colls, meshes[:3]))


def wardrobe_dir(root):
    return os.path.join(root, "Assets", "mv", "pro", "lib", "char", "hm08", "outfit")


def asset_path(wd, oid, m=None):
    """资产库 .blend 路径。manifest 的 library_relative 是唯一事实源；
    缺失时优先平铺 outfit_<id>.blend，再回退旧的 <id>/outfit.blend。

    2026-11-08 起资产库统一平铺在 Assets/mv/pro/lib/char/hm08/outfit/
    的 outfit_<id>.blend，三套均为平铺布局；旧 <id>/outfit.blend 仅作兼容回退。
    """
    if m:
        for o in m.get("outfits", []):
            rel = o.get("library_relative") if o.get("id") == oid else None
            if rel:
                cand = os.path.join(project_root(),
                                    *str(rel).replace("\\", "/").split("/"))
                if os.path.isfile(cand):
                    return cand
    flat = os.path.join(wd, "outfit_%s.blend" % oid)
    if os.path.isfile(flat):
        return flat
    return os.path.join(wd, oid, "outfit.blend")


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def project_relative(path, root):
    """工程根相对路径，仅用于迁移校验；不改动 .blend 里已有的绝对路径。"""
    try:
        return os.path.relpath(path, root).replace("\\", "/")
    except ValueError:
        return None


def image_entries(root):
    """收集 mmd_base_tex 贴图：绝对路径 / 工程相对路径 / sha256 / 可解析性。

    工程约定 .blend 内必须保持绝对路径（主文件 link 时 // 会失效），
    所以这里只额外记录相对路径与哈希，不改任何 image.filepath。
    """
    out = []
    for mat in sorted(bpy.data.materials, key=lambda m: m.name):
        if not (mat.use_nodes and mat.node_tree):
            continue
        tex = mat.node_tree.nodes.get(MMD_TEX)
        if tex is None or tex.type != 'TEX_IMAGE' or tex.image is None:
            continue
        img = tex.image
        abs_path = ""
        if img.filepath:
            abs_path = os.path.normpath(
                bpy.path.abspath(img.filepath, library=img.library))
        exists = bool(abs_path) and os.path.isfile(abs_path)
        out.append({
            "material": mat.name,
            "image": img.name,
            "packed": img.packed_file is not None,
            "absolute": abs_path,
            "project_relative": project_relative(abs_path, root) if abs_path else None,
            "sha256": sha256_file(abs_path) if exists else None,
            "bytes": os.path.getsize(abs_path) if exists else None,
            "exists": exists,
        })
    return out


def detect_preset(root, textures, explicit):
    """从声明 / 贴图目录推断换色 preset，并检测 preset 与贴图是否脱节。"""
    env = os.environ.get("MV_OUTFIT_PRESET", "").strip().lower()
    declared = (explicit or env or None)
    found = set()
    for t in textures:
        # 用工程相对路径推断：绝对路径的构建机前缀里若含 outfit_xxx
        # 目录，会被误当成第二个 preset，触发「贴图跨多个目录」误报。
        src = (t.get("project_relative") or
               t["absolute"]).replace("\\", "/")
        for m in re.finditer(r"outfit_([A-Za-z0-9_\-]+)", src):
            found.add(m.group(1).lower())
    name = declared or (next(iter(found)) if len(found) == 1 else None)
    info = {
        "name": name,
        "declared_by": "arg" if explicit else ("env" if env else "inferred"),
        "detected_from_textures": sorted(found),
        "recolor_map": None,
        "recolor_map_exists": False,
        "map_preset": None,
        "mismatch": [],
    }
    if name:
        rp = os.path.join(root, "Assets", "mv", "pro", "lib", "char", "SourMiku",
                          "outfit_" + name, "recolor_map.json")
        info["recolor_map"] = rp
        info["recolor_map_exists"] = os.path.isfile(rp)
        if info["recolor_map_exists"]:
            try:
                with open(rp, "r", encoding="utf-8") as f:
                    info["map_preset"] = json.load(f).get("preset")
            except Exception as e:
                info["mismatch"].append("recolor_map.json 读取失败: %r" % e)
            if info["map_preset"] and info["map_preset"] != name:
                info["mismatch"].append(
                    "recolor_map.json preset=%s，与 %s 不一致" %
                    (info["map_preset"], name))
        else:
            info["mismatch"].append("找不到 recolor_map.json: %s" % rp)
    if declared and found and declared not in found:
        info["mismatch"].append("声明 preset=%s，贴图却落在 %s" %
                               (declared, sorted(found)))
    if len(found) > 1:
        info["mismatch"].append("贴图跨多个 outfit_<preset> 目录: %s" % sorted(found))
    if not name:
        info["mismatch"].append("无法确定 preset（贴图不在 outfit_<preset> 下）")
    for t in textures:
        if not t["exists"] and not t["packed"]:
            info["mismatch"].append("贴图不可解析: %s" % t["material"])
    info["matched"] = bool(name) and not info["mismatch"]
    return info


def compare_snapshot(m, textures):
    """资产库 manifest 里的贴图快照 vs 当前 .blend 的贴图哈希。

    wardrobe 的 outfit.blend 与清单是某一刻换色 preset 的快照；
    若之后跑了 apply_chuying_outfit.py 换 preset 却没重建 wardrobe，
    这里会报差异，避免装配层把「樱色贴图」配到「night 快照」上。
    """
    preset = (m or {}).get("preset")
    if not isinstance(preset, dict):
        return {"checked": False, "diffs": [], "matched": False,
                "reason": "manifest 无有效 preset 快照（旧版/损坏清单）"}
    snap = {x.get("material"): x.get("sha256")
            for x in (preset.get("textures") or []) if isinstance(x, dict)}
    cur = {x.get("material"): x.get("sha256") for x in textures}
    diffs = []
    # 双向比对：快照里有、当前 .blend 里被删或并掉的材质也必须报
    for mat in sorted(set(snap) - set(cur), key=str):
        diffs.append("%s 在当前 .blend 缺失" % mat)
    for mat, sha in sorted(cur.items(), key=lambda kv: str(kv[0])):
        if mat not in snap:
            diffs.append("%s 不在快照里" % mat)
        elif sha is None or snap[mat] is None:
            # 两边都为 None 时不能判等，否则「贴图文件缺失」被当成匹配
            diffs.append("%s 贴图哈希不可得（文件缺失或 packed）" % mat)
        elif snap[mat] != sha:
            diffs.append("%s 贴图哈希变化" % mat)
    return {"checked": True, "preset": preset.get("name"),
            "diffs": diffs, "matched": not diffs}


def physics_of(entries):
    """每套的物理修改器开关 / 缓存与绑定状态。"""
    out = []
    for oid, cname in entries:
        coll = bpy.data.collections[cname]
        pieces = []
        for o in coll.objects:
            if o.type != 'MESH':
                continue
            mods = []
            for m in o.modifiers:
                if m.type not in PHYS_MODS:
                    continue
                rec = {"name": m.name, "type": m.type,
                       "show_viewport": m.show_viewport,
                       "show_render": m.show_render}
                if m.type == 'CLOTH':
                    pc = m.point_cache
                    rec.update({"is_baked": bool(pc.is_baked),
                                "frame_start": pc.frame_start,
                                "frame_end": pc.frame_end})
                elif m.type == 'SURFACE_DEFORM':
                    rec.update({"is_bound": bool(m.is_bound),
                                "target": m.target.name if m.target else None})
                mods.append(rec)
            pieces.append({"object": o.name, "modifiers": mods})
        out.append({"id": oid, "collection": cname,
                    "hidden_viewport": coll.hide_viewport, "pieces": pieces})
    return out


def apply_physics_idle(entries, active_cname, mode):
    """让插件的 per-piece Physics 开关与实际修改器共用同一个状态源。

    插件侧：`ob.MustardUI_OutfitSettings.physics` 的 `update_physics`
    （`outfits/definitions.py:46-58`）会写 CLOTH / SOFT_BODY / NODES
    的 `show_viewport` / `show_render` 与 `obj.collision.use`。
    脚本侧：插件不碰 SURFACE_DEFORM，也不改 COLLISION 修改器的
    `show_viewport`，这三类仍由这里显式补齐。
    两边同步后，GUI 面板 Physics 按钮显示什么、实际就是什么；
    用户点面板也不会和 `--physics-idle` 打架。
    Body 的 COLLISION 是全局碰撞体，不在任何 outfit 内，保持常开。
    """
    if mode == "keep":
        return {"policy": mode, "changed": 0, "physics_toggles": 0,
                "consistent": None}
    changed = 0
    toggled = 0
    consistent = True
    for _, cname in entries:
        desired = (True if mode == "restore" else cname == active_cname)
        for o in bpy.data.collections[cname].objects:
            if o.type != 'MESH':
                continue
            if any(m.type in PHYS_MODS for m in o.modifiers):
                try:
                    st = o.MustardUI_OutfitSettings
                    if bool(st.physics) != desired:
                        st.physics = desired
                        toggled += 1
                    if bool(st.physics) != desired:
                        consistent = False
                except Exception as e:
                    consistent = False
                    log("PHYS.WARN", "%s 无法同步 Physics 标记: %r" % (o.name, e))
            for m in o.modifiers:
                if m.type not in PHYS_MODS:
                    continue
                if m.show_viewport != desired or m.show_render != desired:
                    m.show_viewport = desired
                    m.show_render = desired
                    changed += 1
            # 复核最终状态：插件的 update 可能在 st.physics 之后回写修改器，
            # 只看「这一轮改了几处」会把最终不一致也判成 consistent=True。
            leftover = [m.name for m in o.modifiers
                        if m.type in PHYS_MODS and
                        (m.show_viewport != desired or m.show_render != desired)]
            if leftover:
                consistent = False
                log("PHYS.WARN", "%s 物理修改器未就位: %s" % (o.name, leftover))
            # 插件 update_physics 还写 obj.collision.use。以前只核对
            # show_viewport/show_render，会出现「Physics=ON 但 collision
            # 仍关」的隐性不一致；这里对该值做同样的兜底与复核。
            try:
                coll = getattr(o, "collision", None)
                if (coll is not None and
                        any(m.type == 'COLLISION' for m in o.modifiers)):
                    if bool(coll.use) != desired:
                        coll.use = desired
                        changed += 1
                    if bool(coll.use) != desired:
                        consistent = False
                        log("PHYS.WARN", "%s collision.use 未就位" % o.name)
            except Exception as e:
                log("PHYS.WARN", "%s collision.use 校验跳过: %r" % (o.name, e))
    return {"policy": mode, "changed": changed,
            "physics_toggles": toggled, "consistent": consistent,
            "note": "插件 update_physics 管 CLOTH/collision.use，脚本补齐并复核 "
                    "SURFACE_DEFORM/COLLISION show_* 与 collision.use；"
                    "Body 的 COLLISION 不属于 outfit，保持常开"}


def mustardui_state(arm, m, entries):
    """把插件配置与清单决策表比对，写进状态契约供 doctor / GUI 排查。"""
    rs = arm.MustardUI_RigSettings
    # 插件版本差异：SimplifySettings / PhysicsSettings / SceneSettings 缺一
    # 都不该让整份状态契约崩掉，要退化成可诊断的 mismatch。
    sim = getattr(arm, "MustardUI_SimplifySettings", None)
    ps = getattr(arm, "MustardUI_PhysicsSettings", None)
    sc = getattr(bpy.context.scene, "MustardUI_Settings", None)
    mui_cfg = (m or {}).get("mustardui") or {}
    expected = mui_cfg.get("policy") or {}
    actual, mismatch = {}, []
    if not expected:
        mismatch.append("清单无 mustardui.policy 决策表（需重建 wardrobe）")
    for key in sorted(set(MUI_POLICY_KEYS) ^ set(expected), key=str):
        mismatch.append("白名单与清单键不一致: %s" % key)
    for key, spec in expected.items():
        if not hasattr(rs, key):
            mismatch.append("%s 属性缺失" % key)
            continue
        val = bool(getattr(rs, key))
        actual[key] = val
        if val != bool(spec.get("enabled")):
            mismatch.append("%s=%s 期望 %s" %
                            (key, val, spec.get("enabled")))
    simp_expected = mui_cfg.get("simplify_policy") or {}
    simp_actual, simp_mismatch = {}, []
    if not simp_expected:
        simp_mismatch.append("清单无 simplify_policy（旧版清单）")
    for key in sorted(set(MUI_SIMPLIFY_KEYS) ^ set(simp_expected), key=str):
        simp_mismatch.append("Simplify 白名单与清单键不一致: %s" % key)
    for key, spec in simp_expected.items():
        if not hasattr(sim, key):
            simp_mismatch.append("Simplify.%s 属性缺失" % key)
            continue
        val = bool(getattr(sim, key))
        simp_actual[key] = val
        if val != bool(spec.get("enabled")):
            simp_mismatch.append("Simplify.%s=%s 期望 %s" %
                                 (key, val, spec.get("enabled")))
    p_arm = (sc.panel_model_selection_armature if sc is not None else None)
    viewport_sel = (bool(sc.viewport_model_selection)
                    if sc is not None else True)
    pieces = {}
    for _, cname in entries:
        for o in bpy.data.collections[cname].objects:
            if o.type == 'MESH' and any(x.type in PHYS_MODS
                                        for x in o.modifiers):
                pieces[o.name] = bool(o.MustardUI_OutfitSettings.physics)
    return {
        "created": bool(arm.MustardUI_created),
        "enable": bool(arm.MustardUI_enable),
        "outfits": [x.collection.name for x in rs.outfits_collections
                    if x.collection],
        "direct_panel_mode": (not viewport_sel and p_arm is not None),
        "panel_armature": p_arm.name if p_arm else None,
        "policy_expected": {k: v["enabled"] for k, v in expected.items()},
        "policy_actual": actual,
        "policy_match": not mismatch,
        "policy_mismatch": mismatch,
        "simplify_expected": {k: v.get("enabled")
                              for k, v in simp_expected.items()},
        "simplify_actual": simp_actual,
        "simplify_match": not simp_mismatch,
        "simplify_mismatch": simp_mismatch,
        "piece_physics": pieces,
        "physics_items": len(ps.items) if ps is not None else -1,
        "physics_enable_ui": (bool(ps.enable_ui) if ps is not None else None),
        "hair_collection": (rs.hair_collection.name
                            if getattr(rs, "hair_collection", None) else None),
    }


def collect_state(arm, entries, m, args, native_ok, fallback, physics_info, root):
    rs = arm.MustardUI_RigSettings
    active_cname = rs.outfits_list
    active_id = next((oid for oid, c in entries if c == active_cname), None)
    vl = bpy.context.view_layer
    visible = []
    outfits = []
    for oid, cname in entries:
        coll = bpy.data.collections[cname]
        outfits.append({
            "id": oid, "collection": cname,
            "hidden_viewport": coll.hide_viewport,
            "hidden_render": coll.hide_render,
            "pieces": [o.name for o in coll.objects if o.type == 'MESH'],
        })
        for o in coll.objects:
            if o.type == 'MESH' and o.visible_get(view_layer=vl):
                visible.append({
                    "outfit": oid, "collection": cname, "name": o.name,
                    "vertices": len(o.data.vertices),
                    "materials": [x.name if x else None for x in o.data.materials],
                    "modifiers": [{"name": x.name, "type": x.type,
                                   "show_viewport": x.show_viewport}
                                  for x in o.modifiers],
                })
    body = bpy.data.objects[BODY_NAME]
    mask = next((x for x in body.modifiers if x.type == 'MASK'), None)
    viewport = []
    for scr in bpy.data.screens:
        for area in scr.areas:
            if area.type == 'VIEW_3D':
                sh = area.spaces.active.shading
                viewport.append({"screen": scr.name, "type": sh.type,
                                 "color_type": sh.color_type})
    wd = wardrobe_dir(root)
    assets = []
    for oid, _ in entries:
        p = asset_path(wd, oid, m)
        ok = os.path.isfile(p)
        assets.append({"id": oid, "library": p, "exists": ok,
                       "bytes": os.path.getsize(p) if ok else None,
                       "library_collection": "Wardrobe_%s" % oid})
    textures = image_entries(root)
    preset = detect_preset(root, textures, args.preset)
    snapshot = compare_snapshot(m, textures)
    cloth_info = (check_cloth(visible) if args.check_cloth else
                  {"checked": False, "reason": "未启用 --check-cloth"})
    mui = mustardui_state(arm, m, entries)
    warnings = list(preset["mismatch"]) + list(snapshot.get("diffs", []))
    if snapshot.get("checked") is False:
        # 旧版/损坏清单会让 compare_snapshot 返回 matched=False 但 diffs 为空，
        # 只合并 diffs 会得出 verdict=PASS，必须把 reason 也计入。
        warnings.append("贴图快照未校验: %s" %
                        (snapshot.get("reason") or "未知原因"))
    warnings += ["资产库缺失: %s" % a["id"] for a in assets if not a["exists"]]
    if native_ok is False:
        warnings.append("MustardUI 原生切换未生效，使用了兜底显隐")
    if not all(v["type"] == 'SOLID' and v["color_type"] == 'TEXTURE'
               for v in viewport):
        warnings.append("存在非 SOLID/TEXTURE 视口，贴图可能不显示")
    for r in cloth_info.get("results", []):
        if r.get("skipped"):
            warnings.append("布料形变未验证: %s" % r["skipped"])
        elif not r.get("deforming"):
            warnings.append("布料 60↔75 帧无形变: %s" % r["object"])
    warnings += ["MustardUI 配置: %s" % x for x in mui["policy_mismatch"]]
    warnings += ["MustardUI Simplify: %s" % x
                 for x in mui["simplify_mismatch"]]
    if not mui["direct_panel_mode"]:
        warnings.append("MustardUI Direct Panel Mode 未配，原生切换会静默失效")
    if physics_info.get("consistent") is False:
        warnings.append("per-piece Physics 标记与实际修改器状态不一致")
    return {
        "schema_version": 1,
        "generated": time.strftime("%Y-%m-%d %H:%M:%S"),
        "source_blend": bpy.data.filepath,
        "saved_blend": os.path.abspath(args.save) if args.save else None,
        "character": (m or {}).get("character", "初音"),
        "skeleton": ARM_NAME,
        "active_outfit": {"id": active_id, "collection": active_cname},
        "default_outfit": (m or {}).get("default_outfit"),
        "native_switch": native_ok,
        "fallback_applied": fallback,
        "visible_pieces": visible,
        "outfits": outfits,
        "body_mask": {"modifier": mask.name if mask else None,
                      "vertex_group": mask.vertex_group if mask else None,
                      "show_viewport": mask.show_viewport if mask else None},
        "viewport": viewport,
        "preset": preset,
        "snapshot": snapshot,
        "textures": textures,
        "physics": {"idle": physics_info, "per_outfit": physics_of(entries)},
        "mustardui": mui,
        "cloth": cloth_info,
        "assets": assets,
        "warnings": warnings,
        "verdict": "PASS" if not warnings else "PASS_WITH_WARN",
    }


def check_cloth(visible_pieces):
    """活动套装含 CLOTH 时，在可见状态比较 60↔75 帧形变。

    隐藏对象会被 depsgraph 跳过修改器，delta=0 只能说明「没在算」，
    不能据此判断缓存丢了；所以先确认可见再评估，并恢复原帧。
    """
    scene = bpy.context.scene
    orig = scene.frame_current
    dg = bpy.context.evaluated_depsgraph_get()
    out = {"checked": False, "reason": None, "results": []}
    targets = [p["name"] for p in visible_pieces
               if any(m["type"] == 'CLOTH' for m in p["modifiers"])]
    if not targets:
        out["reason"] = "当前可见套装没有 CLOTH 修改器"
        return out
    out["checked"] = True
    try:
        for name in targets:
            o = bpy.data.objects[name]
            if o.hide_viewport or not o.visible_get(
                    view_layer=bpy.context.view_layer):
                out["results"].append({"object": name, "skipped": "对象不可见"})
                continue
            samples = []
            for f in (60, 75):
                scene.frame_set(f)
                dg.update()
                ev = o.evaluated_get(dg)
                me = ev.to_mesh()
                samples.append([tuple(v.co) for v in me.vertices])
                ev.to_mesh_clear()
            n = min(len(samples[0]), len(samples[1]))
            delta = max((sum((samples[0][i][k] - samples[1][i][k]) ** 2
                             for k in range(3)) ** 0.5
                         for i in range(n)), default=0.0)
            out["results"].append({"object": name, "verts": n,
                                   "frame_60_75_delta": round(delta, 6),
                                   "deforming": delta > 1e-4})
    finally:
        scene.frame_set(orig)
    return out


def write_state(path, state):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
    log("STATE", "%s verdict=%s warnings=%d" %
        (path, state["verdict"], len(state["warnings"])))
    for w in state["warnings"]:
        log("STATE.WARN", w)


def main():
    args = parse_args()
    root = project_root()
    m = manifest()
    if args.check_assets:
        check_assets(m)
    arm_obj = bpy.data.objects[ARM_NAME]
    arm = arm_obj.data
    if not hasattr(arm, "MustardUI_RigSettings"):
        raise RuntimeError("MustardUI 未启用， outfit 配置不可读")
    rs = arm.MustardUI_RigSettings
    entries = [(x.collection.name.replace("Outfit_", "").lower(),
                x.collection.name)
               for x in rs.outfits_collections if x.collection]

    if m:
        id_map = {o["id"]: o["collection"] for o in m["outfits"]}
        log("MANIFEST", "version=%s %d outfits, default=%s preset=%s" %
            (m.get("version"), len(m["outfits"]), m["default_outfit"],
             (m.get("preset") or {}).get("name")))
        for oid in id_map:
            if oid not in [e[0] for e in entries]:
                log("MANIFEST.WARN", "清单里的 %s 未登记到 rig" % oid)
    before = dump(arm, entries)

    native_ok = None
    fallback = False
    physics_info = {"policy": "keep", "changed": 0,
                    "note": "只读校验，未改动物理修改器"}
    if args.outfit:
        cname = resolve(args.outfit, entries)
        # 只设 outfits_list，让 MustardUI 的 outfit_visibility 原生驱动显隐。
        # 若 panel_model_selection_armature 没配，operator 会静默 CANCELLED，
        # 所以必须校验，不能像早期版本那样无条件手动覆盖（会掩盖这个故障）。
        rs.outfits_list = cname
        target = bpy.data.collections[cname]
        native_ok = (not target.hide_viewport) and all(
            bpy.data.collections[c].hide_viewport
            for _, c in entries if c != cname)
        log("SWITCH", "-> %s  MustardUI 原生驱动=%s" % (cname, native_ok))
        if not native_ok:
            fallback = True
            log("SWITCH.WARN", "原生切换未生效，启用兜底手动显隐")
            for _, c in entries:
                coll = bpy.data.collections[c]
                active = (c == cname)
                coll.hide_viewport = not active
                coll.hide_render = not active
                for o in coll.objects:
                    o.hide_viewport = not active
                    o.hide_render = not active
        physics_info = apply_physics_idle(entries, cname, args.physics_idle)
        log("PHYS", "idle=%s changed=%d" %
            (physics_info["policy"], physics_info["changed"]))

    after = dump(arm, entries)
    state = collect_state(arm, entries, m, args, native_ok, fallback,
                          physics_info, root)
    log("STATE", "active=%s visible=%s preset=%s snapshot=%s" %
        (state["active_outfit"]["id"],
         [p["name"] for p in state["visible_pieces"]],
         state["preset"]["name"], state["snapshot"]["matched"]))
    if not args.no_state:
        path = (os.path.abspath(args.state_json) if args.state_json
                else os.path.join(wardrobe_dir(root), "wardrobe_state.json"))
        write_state(path, state)
    if args.save:
        out = os.path.abspath(args.save)
        bpy.context.preferences.filepaths.save_version = 0
        bpy.ops.wm.save_as_mainfile(filepath=out, check_existing=False)
        log("SAVE", out)
    log("RESULT", "before=%s after=%s changed=%s verdict=%s" %
        (before, after, (before != after) if args.outfit else "N/A",
         state["verdict"]))


main()

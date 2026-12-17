# -*- coding: utf-8 -*-
"""Divine Cut 服装试作 · 只读验证脚本（pre / post 两阶段）。

不修改、不保存任何 .blend；不调用 Divine Cut 的 operator
（它们强依赖 bpy.context.area / VIEW_3D，无头 -b 下不可用）。

用法（在 workspace 根目录执行）:
  blender -b <trial.blend> --python validate_divine_cut_fit.py -- --phase pre
  blender -b <trial.blend> --python validate_divine_cut_fit.py -- --phase post
  blender -b <trial.blend> --python validate_divine_cut_fit.py -- --phase post --baseline <pre.json>

pre : 记录干净基线（对象 / 材质 / 贴图），确认这份副本可以安全试作
post: 与基线对比，判定新衣服是否已绑定、已烘焙、可进 wardrobe / FBX

报告: Saved/MV/Log/<YYYYMMDD>/DivineCutFit_<phase>_<stamp>.json
判定: RESULT=PASS | PASS_WITH_WARN | FAIL（warn 不阻断，但必须逐条确认）
"""
import argparse
import glob
import json
import os
import sys
import time

import bpy

_HERE = os.path.dirname(os.path.abspath(__file__))
_SETUP = os.path.dirname(os.path.dirname(_HERE))
if _SETUP not in sys.path:
    sys.path.insert(0, _SETUP)
import mv_log
LOG_DIR = mv_log.log_dir(stage="qa")

ARM_NAME = "SourMiku_Rigging"
EXPECTED_BONES = 636
MMD_TEX_NODE = "mmd_base_tex"
BODY_MESHES = ("Body", "Face")

# apply_chuying_outfit.py 的 MAT_GROUP 中，实测带 mmd_base_tex 的 14 个材质。
# 新衣服材质若不在此表，night/sakura/mint 改色不会覆盖它。
OUTFIT_MATS = {
    "SourMiku-01", "SourMiku-body", "SourMiku-face", "SourMiku-HL",
    "SourMiku-pants", "SourMiku-メガネ", "SourMiku-白", "SourMiku-目",
    "SourMiku-红", "SourMiku-绿光", "SourMiku-绿裙", "SourMiku-镜片",
    "SourMiku-髮", "SourMiku-髮影",
}

# UE FBX 不认这两类修改器；必须烘焙后移除
FORBIDDEN_MODS = ("CLOTH", "COLLISION")
# 允许存在，但导出前要确认已应用/已烘焙
WARN_MODS = ("SURFACE_DEFORM", "MIRROR")

# 绝不能拿来试作的现有工程
PROTECTED_BLENDS = (
    "最初的声音_5.2.blend", "最初的声音_5.2_night.blend",
    "最初的声音_5.2_night_master.blend",
)

CHECKS = []


def log(msg):
    print("[FIT] %s" % msg)


def ck(name, ok, detail="", level="error"):
    ok = bool(ok)
    CHECKS.append({
        "name": name,
        "ok": ok,
        "level": "info" if ok else level,
        "detail": str(detail),
    })
    tag = "OK  " if ok else ("WARN" if level == "warn" else "FAIL")
    log("%s %-48s %s" % (tag, name, detail))


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--phase", choices=("pre", "post"), default="pre")
    p.add_argument("--baseline", default=None)
    a = p.parse_args(argv)
    return a


def addon_version():
    try:
        import addon_utils
        for m in addon_utils.modules():
            if m.__name__ == "DivineCut":
                return list(getattr(m, "bl_info", {}).get("version", ()))
    except Exception:
        pass
    return None


def snapshot():
    return {
        "objects": sorted(o.name for o in bpy.data.objects),
        "materials": sorted(m.name for m in bpy.data.materials),
        "images": sorted(i.name for i in bpy.data.images),
    }


def image_paths_ok(images):
    bad = []
    for img in images:
        if img.source != "FILE":
            continue
        p = bpy.path.abspath(img.filepath)
        if not os.path.isfile(p):
            bad.append(os.path.basename(img.filepath) or img.name)
    return bad


def has_tex_node(mat):
    if not (mat.use_nodes and mat.node_tree):
        return False
    for n in mat.node_tree.nodes:
        if n.type == "TEX_IMAGE":
            return True
        if n.name == MMD_TEX_NODE or n.type == "TEX_IMAGE" and getattr(n, "image", None):
            return True
    return False


def check_common():
    f = os.path.basename(bpy.data.filepath).lower()
    ck("不是受保护的现有工程",
       f not in [x.lower() for x in PROTECTED_BLENDS],
       "file=%s" % (bpy.data.filepath or "UNSAVED"),
       level="error")

    enabled = "DivineCut" in bpy.context.preferences.addons.keys()
    ck("DivineCut 已启用", enabled,
       "addons=%s bl_info_version=%s" %
       ("yes" if enabled else "no", addon_version()))

    arm = bpy.data.objects.get(ARM_NAME)
    ck("骨架 %s 存在且 636 骨" % ARM_NAME,
       arm is not None and arm.type == "ARMATURE"
       and len(arm.data.bones) == EXPECTED_BONES,
       "bones=%s linked=%s" %
       (len(arm.data.bones) if arm and arm.type == "ARMATURE" else None,
        bool(arm.library) if arm else None))
    ck("骨架为本地可编辑", arm is not None and arm.library is None,
       "linked=%s" % (bool(arm.library) if arm else None))

    linked = [o.name for o in bpy.data.objects if o.library is not None]
    ck("无 linked 对象（可直接编辑）", not linked,
       "linked=%d/%d" % (len(linked), len(bpy.data.objects)))

    for n in BODY_MESHES:
        o = bpy.data.objects.get(n)
        ck("%s 网格存在" % n, o is not None and o.type == "MESH",
           "type=%s" % (o.type if o else "MISSING"))

    tex_mats = [m.name for m in bpy.data.materials
                if m.use_nodes and m.node_tree
                and m.node_tree.nodes.get(MMD_TEX_NODE)]
    ck("mmd_base_tex 材质基线", len(tex_mats) >= 14,
       "count=%d total_mats=%d" % (len(tex_mats), len(bpy.data.materials)))

    bad = image_paths_ok(bpy.data.images)
    ck("贴图路径全部可解析", not bad, "missing=%s" % bad)


def check_pre():
    log("phase=pre  file=%s" % bpy.data.filepath)
    check_common()
    cloth = [(o.name, md.type) for o in bpy.data.objects
             for md in o.modifiers if md.type in FORBIDDEN_MODS]
    ck("干净起点：无 Cloth/Collision 修改器", not cloth,
       "found=%s" % cloth[:6], level="warn")
    return snapshot()


def find_baseline(explicit):
    if explicit:
        return explicit
    found = glob.glob(os.path.join(LOG_DIR, "DivineCutFit_pre_*.json"))
    return max(found, key=os.path.getmtime) if found else None


def check_post(base_path):
    log("phase=post  file=%s" % bpy.data.filepath)
    check_common()
    ck("找到 pre 基线", bool(base_path) and os.path.isfile(base_path),
       "baseline=%s" % base_path)
    if not (base_path and os.path.isfile(base_path)):
        return None
    with open(base_path, "r", encoding="utf-8") as f:
        base = json.load(f)
    snap0 = base.get("snapshot", {})

    new_objs = [o for o in bpy.data.objects
                if o.name not in set(snap0.get("objects", []))
                and o.type == "MESH"]
    ck("新增服装网格 >=1", len(new_objs) >= 1,
       "new=%s" % [o.name for o in new_objs][:10])
    if not new_objs:
        return None

    arm = bpy.data.objects.get(ARM_NAME)
    bone_names = set(b.name for b in arm.data.bones) if arm else set()

    for o in new_objs:
        mods = [md.type for md in o.modifiers]
        arm_mods = [md for md in o.modifiers
                    if md.type == "ARMATURE" and md.object is arm]
        ck("[%s] ARMATURE 绑定 %s" % (o.name, ARM_NAME),
           bool(arm_mods), "mods=%s" % mods)

        vg = [g.name for g in o.vertex_groups]
        ck("[%s] 顶点组含骨架骨名" % o.name,
           bool(vg) and any(n in bone_names for n in vg),
           "groups=%d matched=%d" %
           (len(vg), sum(1 for n in vg if n in bone_names)))

        unw = sum(1 for v in o.data.vertices if not v.groups)
        ck("[%s] 无未赋权顶点" % o.name, unw == 0,
           "unweighted=%d/%d" % (unw, len(o.data.vertices)))

        bad_mods = [m for m in mods if m in FORBIDDEN_MODS]
        ck("[%s] 无 Cloth/Collision 残留（FBX 不认）" % o.name,
           not bad_mods, "bad=%s" % bad_mods)

        warn_mods = [m for m in mods if m in WARN_MODS]
        ck("[%s] SurfaceDeform/Mirror 已处理" % o.name,
           not warn_mods, "warn=%s" % warn_mods, level="warn")

        caches = []
        for md in o.modifiers:
            pc = getattr(md, "point_cache", None)
            if pc is not None:
                caches.append((md.name, bool(getattr(pc, "is_baked", False))))
        ck("[%s] point_cache 已烘焙" % o.name,
           all(b for _, b in caches), "caches=%s" % caches, level="warn")

    new_mats = [m for m in bpy.data.materials
                if m.name not in set(snap0.get("materials", []))]
    ck("新增材质有贴图节点（FBX 友好）",
       all(has_tex_node(m) for m in new_mats) if new_mats else True,
       "new_mats=%s" % [m.name for m in new_mats][:10], level="warn")
    uncovered = [m.name for m in new_mats if m.name not in OUTFIT_MATS]
    ck("新材质已纳入换装 MAT_GROUP",
       not uncovered,
       "uncovered=%s（需扩 apply_chuying_outfit.py 的 MAT_GROUP）" % uncovered,
       level="warn")

    new_imgs = [i for i in bpy.data.images
                if i.name not in set(snap0.get("images", []))]
    bad = image_paths_ok(new_imgs)
    ck("新增贴图路径可解析（须绝对路径）", not bad,
       "new=%d missing=%s" % (len(new_imgs), bad))

    # export_chuying_fbx.py 的 MESH_NAMES 默认只含 ("Body", "Face")；
    # 用户扩展过就应判 PASS，不能无条件 WARN。
    import re
    fb_names = set(BODY_MESHES)
    try:
        with open(os.path.join(_HERE, "adapters", "chuying", "export_chuying_fbx.py"), "r",
                  encoding="utf-8") as fh:
            for line in fh:
                s = line.strip()
                if s.startswith("MESH_NAMES"):
                    m = re.search(r"\(([^)]*)\)", s)
                    if m:
                        fb_names = set(re.findall(r'["\']([^"\']+)["\']',
                                                  m.group(1)))
                    break
    except Exception:
        pass
    missing_fb = [o.name for o in new_objs if o.name not in fb_names]
    ck("FBX 导出清单包含新网格", not missing_fb,
       "MESH_NAMES=%s 缺=%s（需扩 export_chuying_fbx.py）" %
       (sorted(fb_names), missing_fb[:10]), level="warn")

    return {"new_objects": [o.name for o in new_objs],
            "new_materials": [m.name for m in new_mats],
            "new_images": [i.name for i in new_imgs]}


def main():
    a = parse_args()
    os.makedirs(LOG_DIR, exist_ok=True)
    snap = None
    extra = None
    if a.phase == "pre":
        snap = check_pre()
    else:
        extra = check_post(find_baseline(a.baseline))

    fails = [c for c in CHECKS if not c["ok"] and c["level"] == "error"]
    warns = [c for c in CHECKS if not c["ok"] and c["level"] == "warn"]
    verdict = "FAIL" if fails else ("PASS_WITH_WARN" if warns else "PASS")

    out = {
        "phase": a.phase,
        "blend": bpy.data.filepath,
        "blender": bpy.app.version_string,
        "divinecut_bl_info_version": addon_version(),
        "generated": time.strftime("%Y-%m-%d %H:%M:%S"),
        "verdict": verdict,
        "counts": {"checks": len(CHECKS), "fail": len(fails),
                   "warn": len(warns)},
        "checks": CHECKS,
        "snapshot": snap,
        "delta": extra,
    }
    path = os.path.join(LOG_DIR, "DivineCutFit_%s_%s.json" %
                        (a.phase, time.strftime("%H%M%S")))
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    log("RESULT=%s checks=%d fail=%d warn=%d" %
        (verdict, len(CHECKS), len(fails), len(warns)))
    log("report -> %s" % path)
    log("本脚本只读，未修改或保存任何 .blend")


main()

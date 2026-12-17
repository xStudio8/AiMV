#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Human Generator 3D 无头生成「亚洲角色」资产。

每个角色单独跑一个 Blender 进程，避免 HG 的全局状态在多次生成之间串味：

  blender.exe -b --python Scripts/MV/workflow/s02_model/adapters/humgen/generate_humgen_roles.py -- --role HG_Asian_M_Ben
  blender.exe -b --python Scripts/MV/workflow/s02_model/adapters/humgen/generate_humgen_roles.py -- --role HG_Asian_M_Ben --probe
  blender.exe -b <role>.blend --python Scripts/MV/workflow/s02_model/adapters/humgen/generate_humgen_roles.py -- --role <key> --verify

产物（默认目录 Assets/mv/pro/lib/char/HumGen/）：
  <role>.blend        角色工程（外部贴图已打包，可独立搬走）
  humgen_roles.json   4 次调用合并写入的生成清单

实测约定（HG 3D / Blender 5.2）：
  - from_preset 必须 prettify_eevee=False，否则无头下会去改 EEVEE 设置。
  - 不调用任何 modal / invoke_props_dialog / context.area 相关 operator。
  - 保存用 relative_remap=False + pack_all()，因为 HG 贴图是内容库绝对路径。
"""
import argparse
import json
import os
import random
import sys
import traceback
from datetime import datetime

import bpy

ROLES = {
    "HG_Asian_M_Ben": {
        "gender": "male", "label": "亚洲帅哥 1", "preset": "Ben", "seed": 101, "height_cm": 180,
        "hair": "Regular\\Combed Stylized.json", "outfit": "Casual\\Stylish_Casual.blend",
    },
    "HG_Asian_M_Liam": {
        "gender": "male", "label": "亚洲帅哥 2", "preset": "Liam", "seed": 102, "height_cm": 178,
        "hair": "Short\\Short Side Part.json", "outfit": "Office\\Open_Suit.blend",
    },
    "HG_Asian_F_Abby": {
        "gender": "female", "label": "亚洲美女 1", "preset": "Abby", "seed": 201, "height_cm": 168,
        "hair": "Long\\Wavy Bob Bangs.json", "outfit": "Casual\\Stylish_Casual.blend",
    },
    "HG_Asian_F_Jane": {
        "gender": "female", "label": "亚洲美女 2", "preset": "Jane", "seed": 202, "height_cm": 165,
        "hair": "Long\\Medium Side Part.json", "outfit": "Extra Outfits Pack\\Dress.blend",
    },
}

# 明显不搭「都市帅哥/美女」的内容，选鞋时排除
FOOTWEAR_BANNED = ("Pirate", "Flight Suit", "Lab Tech")


def find_root():
    d = os.path.dirname(os.path.abspath(__file__))
    for _ in range(8):
        if os.path.isfile(os.path.join(d, "VirtualStudio.uproject")):
            return d
        parent = os.path.dirname(d)
        if parent == d:
            break
        d = parent
    raise RuntimeError("找不到工程根（VirtualStudio.uproject）")


ROOT = find_root()
OUT_DIR = os.path.join(ROOT, "Assets", "mv", "pro", "lib", "char", "HumGen")
MANIFEST = os.path.join(OUT_DIR, "humgen_roles.json")


def log(*parts):
    print("HG_ROLE:", *parts, flush=True)


def clean_scene():
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)


def resolve_preset(gender, name):
    from HumGen3D import Human
    opts = list(Human.get_preset_options(gender, "Asian"))
    target = name + ".json"
    for opt in opts:
        if os.path.basename(opt.replace("\\", "/")).lower() == target.lower():
            return opt
    raise RuntimeError("亚洲预设 %s 不在 get_preset_options(%r, 'Asian') 里: %s"
                       % (name, gender, opts[:8]))


def choose(ctx, obj, rng, label, preferred=None, banned=()):
    """从 pcoll 内容里按偏好取一项；兼容 get_options 的两种签名。"""
    try:
        opts = list(obj.get_options(ctx, "All"))
    except (TypeError, ValueError):
        opts = list(obj.get_options(ctx))
    if not opts:
        raise RuntimeError("%s 无可用内容项" % label)

    def norm(path):
        return path.replace("\\", "/").lower()

    pool = [o for o in opts if not any(b.lower() in norm(o) for b in banned)] or opts
    if preferred:
        want = norm(preferred)
        hits = [o for o in pool if want in norm(o)] or [o for o in opts if want in norm(o)]
        if hits:
            return hits[0]
    return rng.choice(pool)


def decorate(human, ctx, rng, spec, steps):
    """给预设人补头发 / 衣服 / 鞋 / 身高；单步失败不影响主体保存。"""

    def run(name, fn):
        try:
            detail = fn()
            steps.append({"step": name, "status": "OK", "detail": str(detail)[:240]})
            log("  step=%s OK %s" % (name, str(detail)[:120]))
        except Exception as exc:
            steps.append({"step": name, "status": "FAIL", "detail": repr(exc)[:400]})
            log("  step=%s FAIL %r" % (name, exc))

    def hair():
        item = choose(ctx, human.hair.regular_hair, rng, "regular_hair",
                      preferred=spec["hair"])
        human.hair.regular_hair.set(item, ctx)
        return item

    run("hair", hair)
    run("eyebrows_color", lambda: human.hair.eyebrows.randomize_color())
    run("hair_quality", lambda: human.hair.set_hair_quality("medium"))

    def outfit():
        item = choose(ctx, human.clothing.outfit, rng, "outfit",
                      preferred=spec["outfit"])
        human.clothing.outfit.set(item, ctx)
        return item

    run("outfit", outfit)

    def footwear():
        item = choose(ctx, human.clothing.footwear, rng, "footwear",
                      banned=FOOTWEAR_BANNED)
        human.clothing.footwear.set(item, ctx)
        return item

    run("footwear", footwear)

    def cloth_resolution():
        count = 0
        for cloth in human.clothing.outfit.objects:
            human.clothing.outfit.set_texture_resolution(cloth, "medium")
            count += 1
        return "cloth_objects=%d" % count

    run("cloth_resolution", cloth_resolution)
    steps.append({"step": "expression", "status": "SKIP",
                  "detail": "保持中性表情，便于后续 MV 动画/表情驱动"})
    run("height", lambda: human.height.set(spec["height_cm"], ctx, realtime=False))


def stats():
    objs = list(bpy.data.objects)
    meshes = [o for o in objs if o.type == "MESH"]
    rigs = [o for o in objs if o.type == "ARMATURE"]
    images = [i for i in bpy.data.images if i.source == "FILE"]
    hair = []
    for o in meshes:
        for ps in getattr(o, "particle_systems", []):
            hair.append({"object": o.name, "name": ps.name,
                         "count": len(ps.particles), "type": ps.settings.type})
    return {
        "objects": len(objs),
        "meshes": [o.name for o in meshes],
        "rigs": [o.name for o in rigs],
        "bones": sum(len(r.data.bones) for r in rigs),
        "materials": len(bpy.data.materials),
        "images": len(images),
        "images_packed": sum(1 for i in images if i.packed_file),
        "hair_particles": hair,
        "object_types": sorted({o.type for o in objs}),
    }


def probe(human, ctx):
    log("PROBE objects:")
    for o in bpy.data.objects:
        log("  OBJ", o.name, o.type, "parent=%s" % (o.parent.name if o.parent else "-"),
            "mats=%s" % ",".join(m.name for m in getattr(o.data, "materials", []) if m))
    for label, getter in (
        ("regular_hair", lambda: human.hair.regular_hair.get_options(ctx)),
        ("face_hair", lambda: human.hair.face_hair.get_options(ctx)),
        ("outfit", lambda: human.clothing.outfit.get_options(ctx, "All")),
        ("footwear", lambda: human.clothing.footwear.get_options(ctx, "All")),
    ):
        try:
            opts = list(getter())
            log("PROBE", label, "options=%d" % len(opts), opts[:3])
        except Exception as exc:
            log("PROBE", label, "ERROR", repr(exc))
    try:
        log("PROBE outfit.objects", [o.name for o in human.clothing.outfit.objects])
    except Exception as exc:
        log("PROBE outfit.objects ERROR", repr(exc))
    log("PROBE stats", json.dumps(stats(), ensure_ascii=False))
    log("PROBE image_paths", [i.filepath for i in bpy.data.images if i.source == "FILE"][:6])


def update_manifest(entry):
    data = {"schema": "humgen-roles/v1", "output_dir": "Assets/mv/pro/lib/char/HumGen", "roles": {}}
    if os.path.isfile(MANIFEST):
        try:
            with open(MANIFEST, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except Exception:
            pass
    data.setdefault("roles", {})[entry["key"]] = entry
    data["generated_at"] = datetime.now().isoformat(timespec="seconds")
    with open(MANIFEST, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--role", required=True, choices=sorted(ROLES))
    ap.add_argument("--probe", action="store_true", help="只生成并打印结构，不保存")
    ap.add_argument("--no-pack", action="store_true", help="不打包外部贴图")
    ap.add_argument("--verify", action="store_true", help="只读校验 -b 传入的 .blend")
    args = ap.parse_args(argv)

    if args.verify:
        s = stats()
        head_hair = [h["name"] for h in s["hair_particles"]
                     if "eyebrow" not in h["name"].lower()
                     and "eyelash" not in h["name"].lower()]
        log("VERIFY", os.path.basename(bpy.data.filepath), json.dumps({
            "meshes": s["meshes"], "rigs": s["rigs"], "bones": s["bones"],
            "images": s["images"], "images_packed": s["images_packed"],
            "head_hair": head_hair,
        }, ensure_ascii=False))
        log("DONE verify")
        return

    key = args.role
    spec = ROLES[key]
    rng = random.Random(spec["seed"])
    ctx = bpy.context
    steps = []

    if "HumGen3D" not in ctx.preferences.addons:
        bpy.ops.preferences.addon_enable(module="HumGen3D")

    clean_scene()

    from HumGen3D import Human
    preset = resolve_preset(spec["gender"], spec["preset"])
    log("START", key, spec["label"], "preset=", preset)
    human = Human.from_preset(preset, prettify_eevee=False)
    log("BASE", json.dumps(stats(), ensure_ascii=False))

    if args.probe:
        probe(human, ctx)
        log("DONE probe (未保存)")
        return

    decorate(human, ctx, rng, spec, steps)

    pack_status = "skip"
    if not args.no_pack:
        try:
            bpy.ops.file.pack_all()
            pack_status = "OK"
        except Exception as exc:
            pack_status = "FAIL " + repr(exc)
            steps.append({"step": "pack_all", "status": "FAIL", "detail": repr(exc)[:400]})
    log("PACK", pack_status)

    os.makedirs(OUT_DIR, exist_ok=True)
    blend_path = os.path.join(OUT_DIR, key + ".blend")
    # 重跑覆盖时不生成 .blend1 备份，保持目录里没有多余副本
    ctx.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=blend_path, compress=True, relative_remap=False)

    final = stats()
    entry = {
        "key": key,
        "label": spec["label"],
        "gender": spec["gender"],
        "preset": preset,
        "hair": spec["hair"],
        "outfit": spec["outfit"],
        "seed": spec["seed"],
        "height_cm": spec["height_cm"],
        "blend": "Assets/mv/pro/lib/char/HumGen/%s.blend" % key,
        "blend_bytes": os.path.getsize(blend_path),
        "stats": final,
        "steps": steps,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "blender": bpy.app.version_string,
    }
    update_manifest(entry)
    log("SAVED", blend_path, "bytes=%d" % entry["blend_bytes"])
    log("FINAL", json.dumps(final, ensure_ascii=False))
    log("DONE", key)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        log("FATAL", traceback.format_exc()[-1200:])
        sys.exit(2)

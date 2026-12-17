#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 Character Creator 5 「Blender Pipeline」导出的角色接入工程（无头 Blender）。

前置：CC5 里打开旧项目，菜单 Plugins > Blender Pipeline > Export Character to Blender，
     导出 FBX(Clothed Character) / Target=Blender / Mesh and Motion / Current Pose /
     Delete Hidden Faces / 不嵌贴图。导出会同时产出 <Name>.fbx、<Name>.json、
     贴图目录与 .fbxkey，全部保持在同一目录，不要改名或拆开。

用法：
  blender.exe -b --python Scripts/MV/workflow/s02_model/adapters/cc5/import_cc5_character.py -- --probe
  blender.exe -b --python Scripts/MV/workflow/s02_model/adapters/cc5/import_cc5_character.py -- --fbx <路径> [--name Fritia]
  blender.exe -b <产物.blend> --python Scripts/MV/workflow/s02_model/adapters/cc5/import_cc5_character.py -- --verify

产物：Assets/mv/pro/lib/char/CC5/<name>.blend（贴图打包，可独立搬走）。

实测依据（本机 CC/iC Blender Tools 2.4.4 + Blender 5.2.0 LTS）：
  - 导入入口是 bpy.ops.cc3.importer(param="IMPORT", filepath=...)，不是 Blender 原生 FBX 导入。
  - 以 EXEC_DEFAULT 调用时 self.invoked=False，execute() 走同步分支
    (run_import -> run_build -> run_finish)，不会进 modal/timer，因此 -b 无头可用。
  - 插件 CC5 侧在 I:\\3D\\Reallusion\\Character Creator 5\\Bin64\\OpenPlugin\\Blender Pipeline Plugin。
"""
import argparse
import json
import os
import sys
import traceback
from datetime import datetime

import bpy

ADDON_KEY = "cc_blender_tools-2_4_4"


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
OUT_DIR = os.path.join(ROOT, "Assets", "mv", "pro", "lib", "char", "CC5")


def log(*parts):
    print("CC5_IMPORT:", *parts, flush=True)


def stats():
    objs = list(bpy.data.objects)
    meshes = [o for o in objs if o.type == "MESH"]
    rigs = [o for o in objs if o.type == "ARMATURE"]
    images = [i for i in bpy.data.images if i.source == "FILE"]
    missing = [i.filepath for i in images if not i.packed_file and
               not os.path.isfile(bpy.path.abspath(i.filepath))]
    return {
        "objects": len(objs),
        "meshes": [o.name for o in meshes],
        "rigs": [o.name for o in rigs],
        "bones": sum(len(r.data.bones) for r in rigs),
        "shape_keys": sum(len(o.data.shape_keys.key_blocks) for o in meshes if o.data.shape_keys),
        "materials": len(bpy.data.materials),
        "images": len(images),
        "images_packed": sum(1 for i in images if i.packed_file),
        "images_missing": missing[:10],
    }


def check_payload(fbx):
    """CC Auto Setup 的 JSON 元数据是材质重建的依据，缺了会退化成普通 FBX 导入。"""
    folder = os.path.dirname(fbx)
    stem = os.path.splitext(os.path.basename(fbx))[0]
    sidecars = {}
    for ext in (".json", ".fbxkey"):
        for candidate in (os.path.join(folder, stem + ext),
                          os.path.join(folder, stem + ".fbx" + ext)):
            if os.path.isfile(candidate):
                sidecars[ext] = os.path.basename(candidate)
                break
    textures = [d for d in (os.path.join(folder, stem + ".fbm"),
                            os.path.join(folder, "textures"),
                            os.path.join(folder, stem + "_textures"))
                if os.path.isdir(d)]
    return {"sidecars": sidecars, "texture_dirs": [os.path.basename(d) for d in textures]}


def clean_scene():
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)


def probe():
    enabled = sorted(bpy.context.preferences.addons.keys())
    log("PROBE addon_enabled=", ADDON_KEY in enabled)
    log("PROBE cc3_importer=", hasattr(bpy.ops.cc3, "importer"))
    props = [p.identifier for p in bpy.ops.cc3.importer.get_rna_type().properties]
    log("PROBE importer_props=", json.dumps(props))
    if not (ADDON_KEY in enabled and "filepath" in props):
        raise RuntimeError("插件未启用或 cc3.importer 不可用")
    log("DONE probe (未导入、未保存)")


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--probe", action="store_true", help="只检查插件与导入接口")
    ap.add_argument("--verify", action="store_true", help="只读回读 -b 传入的 .blend")
    ap.add_argument("--fbx", help="CC5 Blender Pipeline 导出的 FBX 路径")
    ap.add_argument("--name", help="产物名，默认取 FBX 文件名")
    ap.add_argument("--with-anim", action="store_true", help="一并导入 FBX 内动作（默认只导角色）")
    ap.add_argument("--no-pack", action="store_true", help="不打包贴图（保持外部路径）")
    args = ap.parse_args(argv)

    if args.probe:
        return probe()
    if args.verify:
        log("VERIFY", os.path.basename(bpy.data.filepath), json.dumps(stats(), ensure_ascii=False))
        log("DONE verify")
        return 0

    if not args.fbx:
        ap.error("需要 --fbx；或改用 --probe / --verify")
    fbx = os.path.abspath(args.fbx)
    if not os.path.isfile(fbx):
        raise RuntimeError("FBX 不存在: %s" % fbx)
    if ADDON_KEY not in bpy.context.preferences.addons:
        raise RuntimeError("未启用 %s，请先在 Blender 偏好设置里勾选" % ADDON_KEY)

    payload = check_payload(fbx)
    log("PAYLOAD", json.dumps(payload, ensure_ascii=False))
    if not payload["sidecars"].get(".json"):
        log("WARN 没找到同名 .json；Auto Setup 的材质/表情重建会不完整，"
            "请确认 CC5 侧是用 Blender Pipeline > Export Character to Blender 导出的")

    clean_scene()
    log("START", fbx)
    result = bpy.ops.cc3.importer(
        param="IMPORT",
        filepath=fbx,
        use_anim=args.with_anim,
        no_build=False,      # 关键：让插件重建 PBR/皮肤/头发材质
        no_rigify=True,      # 保留 CC 原生骨架，后续按 UE 需要再决定是否 Rigify
        zoom=False,          # zoom 会找 3D View，无头下必须关
        use_fake_user=True,
        start_frame=1,
    )
    log("IMPORT_RESULT", result)
    if "FINISHED" not in result:
        raise RuntimeError("导入未正常结束，结果=%s" % result)

    after = stats()
    log("AFTER_IMPORT", json.dumps(after, ensure_ascii=False))
    if not after["rigs"]:
        raise RuntimeError("导入后没有骨架，产物不可用")

    pack_status = "skip"
    if not args.no_pack:
        bpy.ops.file.pack_all()
        pack_status = "OK"
    log("PACK", pack_status)

    name = args.name or os.path.splitext(os.path.basename(fbx))[0]
    os.makedirs(OUT_DIR, exist_ok=True)
    blend = os.path.join(OUT_DIR, name + ".blend")
    bpy.context.preferences.filepaths.save_version = 0   # 重跑不生成 .blend1
    bpy.ops.wm.save_as_mainfile(filepath=blend, compress=True, relative_remap=False)

    final = stats()
    log("SAVED", blend, "bytes=%d" % os.path.getsize(blend))
    log("FINAL", json.dumps(final, ensure_ascii=False))
    log("META", json.dumps({
        "source_fbx": fbx, "payload": payload, "pack": pack_status,
        "blender": bpy.app.version_string,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
    }, ensure_ascii=False))
    log("DONE", name)
    return 0


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        log("FATAL", traceback.format_exc()[-1400:])
        sys.exit(2)

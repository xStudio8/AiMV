# -*- coding: utf-8 -*-
"""把一支 VMD 舞蹈烘焙成 UE 可导入的动画 FBX（只导骨架动画，不带模型网格）。

模块功能：无头 Blender：import_model(PMX) → import_vmd(VMD) → export_scene.fbx
（只选 armature、bake 动画）。导出参数与 export_mmd_from_blender.py 一致，
这样 UE 侧可直接用 Interchange 以 Animation 方式导入成无骨架 AnimSequence。

运行：
  blender.exe -b --python <本文件> -- --pmx <模型.pmx> --vmd <动作.vmd> \
      --out <动画.fbx> [--end 6426] [--scale 1.0]
结果：Saved/MV/Log/<日期>/mmd_vmd_fbx_result.txt
"""
import argparse
import json
import os
import sys
import time

import bpy

_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                      "..", "..", "..", "..", "..", ".."))

# UE FBX 契约单一事实源（Assets/mv/workflow/fbx_contract.py + fbx_export_contract.json）。
# 注意：参照脚本 export_mmd_from_blender.py 用"同目录 import"，但该目录并无
# fbx_contract.py（11-28 收口遗留断链，记 003），这里直接指真实模块位置。
sys.path.insert(0, os.path.join(_ROOT, "Assets", "mv", "workflow"))
import fbx_contract  # noqa: E402
FBX_UE_READY = True   # doctor 用 AST 读这个字面量常量


def log(msg):
    print("[VmdToFbx] %s" % msg, flush=True)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--pmx", required=True)
    p.add_argument("--vmd", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--end", type=int, default=6426)
    p.add_argument("--scale", type=float, default=1.0)
    p.add_argument("--with-mesh", action="store_true",
                   help="一起导出网格；UE Interchange 导入动画需要源里有骨架网格层级")
    a = p.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])

    for path in (a.pmx, a.vmd):
        if not os.path.isfile(path):
            raise RuntimeError("缺输入: %s" % path)
    os.makedirs(os.path.dirname(a.out), exist_ok=True)

    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)

    before = {o.name for o in bpy.data.objects}
    log("import pmx %s" % a.pmx)
    bpy.ops.mmd_tools.import_model(filepath=a.pmx, scale=a.scale,
                                   log_level="ERROR", save_log=False)
    armatures = [o for o in bpy.data.objects
                 if o.type == "ARMATURE" and o.name not in before]
    if not armatures:
        armatures = [o for o in bpy.data.objects if o.type == "ARMATURE"]
    if not armatures:
        raise RuntimeError("PMX 导入后没有 armature")
    arm = armatures[0]
    log("armature=%s bones=%d" % (arm.name, len(arm.data.bones)))

    log("import vmd %s" % a.vmd)
    bpy.ops.mmd_tools.import_vmd(filepath=a.vmd, scale=a.scale,
                                 update_scene_settings=True,
                                 log_level="ERROR", save_log=False)

    scene = bpy.context.scene
    scene.frame_start = 1
    scene.frame_end = a.end
    log("frames %d..%d" % (scene.frame_start, scene.frame_end))

    bpy.ops.object.select_all(action="DESELECT")
    if a.with_mesh:
        for o in bpy.data.objects:
            if o.type in {"ARMATURE", "MESH"}:
                o.select_set(True)
    else:
        arm.select_set(True)
    bpy.context.view_layer.objects.active = arm

    log("export fbx -> %s" % a.out)
    # 16 契约键由 fbx_contract.apply() 强制（与 export_mmd_from_blender.py 一致）；
    # 场景/变体键（bake_anim 等）是 free_keys，保留。
    kw = fbx_contract.apply(dict(
        filepath=a.out, use_selection=True,
        object_types={"ARMATURE", "MESH"} if a.with_mesh else {"ARMATURE"},
        use_armature_deform_only=True,
        bake_anim=True, bake_anim_simplify_factor=0.0,
        bake_anim_step=1.0, bake_anim_use_nla_strips=False,
        bake_anim_use_all_actions=False,
        bake_anim_force_startend_keying=False,
        path_mode="RELATIVE", embed_textures=False,
    ))
    bpy.ops.export_scene.fbx(**kw)
    if not os.path.isfile(a.out):
        raise RuntimeError("FBX 未落盘: %s" % a.out)

    doc = {"pmx": a.pmx, "vmd": a.vmd, "out": a.out,
           "armature": arm.name, "bones": len(arm.data.bones),
           "frames": [1, a.end], "bytes": os.path.getsize(a.out),
           "generated_at": time.strftime("%Y-%m-%d %H:%M:%S")}
    logdir = os.path.join(_ROOT, "Saved", "MV", "Log", time.strftime("%Y%m%d"))
    os.makedirs(logdir, exist_ok=True)
    with open(os.path.join(logdir, "mmd_vmd_fbx_result.txt"), "w", encoding="utf-8") as f:
        f.write(json.dumps(doc, ensure_ascii=False, indent=2) + "\n")
    log("OK bytes=%d" % doc["bytes"])


if __name__ == "__main__":
    main()

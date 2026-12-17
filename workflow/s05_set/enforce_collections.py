# -*- coding: utf-8 -*-
"""集合层级与命名规范执行：03_Physics/04_Anim/05_Set 只做集合归位。

按角色把散落对象归入
  COLLECTION_{CHAR}   ← 角色网格/Mesh 对象
  ENV_{CHAR}          ← 环境、地面、舞台、道具
  RIG_{CHAR}          ← Armature/Empty/灯光/相机
集合在角色集合下，命名建议写 Saved/MV 报告（不落源工程目录）。
用法：blender5.3 -b --factory-startup --python enforce_collections.py
      [-- --root <workflow>] [--stage 03_Physics ...] [--out-dir <dir>]
"""
import argparse
import json
import os
import re
import sys
import time

import bpy

_HERE = os.path.dirname(os.path.abspath(__file__))
_MV_ROOT = _HERE
for _ in range(4):
    if os.path.isdir(os.path.join(_MV_ROOT, "contract")):
        break
    _MV_ROOT = os.path.dirname(_MV_ROOT)
if _MV_ROOT not in sys.path:
    sys.path.insert(0, _MV_ROOT)
from contract.paths import ASSETS, SAVED_MV  # noqa: E402

WF = os.environ.get("MV_S05_WF_ROOT") or os.path.join(ASSETS, "mv", "workflow")
OUT_DIR = os.environ.get("MV_S05_OUT_DIR") or os.path.join(
    SAVED_MV, "Log", time.strftime("%Y-%m-%d"), "s05_set")
STAGES = ("03_Physics", "04_Anim", "05_Set")


def log(m):
    print("[COLL] %s" % m, flush=True)


def ensure_collection(name, parent=None):
    c = bpy.data.collections.get(name)
    if c is None:
        c = bpy.data.collections.new(name)
        (parent or bpy.context.scene.collection).children.link(c)
    elif parent and parent.children.get(c.name) is None:
        parent.children.link(c)
    return c


def classify(obj):
    """按命名/类型粗分角色/环境/装配。"""
    n = obj.name.lower()
    if obj.type in {"MESH"}:
        if any(k in n for k in ("ground", "floor", "stage", "env", "light",
                                "bg", "wall")):
            return "ENV"
        return "CHAR"
    if obj.type in {"ARMATURE", "EMPTY", "LIGHT", "CAMERA"}:
        return "RIG"
    return "RIG"


def enforce_stage(stage, root=None, out_dir=None):
    name = re.sub(r"^\d+_", "", stage)
    base = root or WF
    out = out_dir or OUT_DIR
    fp = os.path.join(base, stage, "roles_verify.blend")
    if not os.path.isfile(fp):
        log("STAGE %s SKIP roles_verify.blend 不存在: %s" % (stage, fp))
        return {"stage": stage, "status": "skip", "file": fp}
    try:
        bpy.ops.wm.open_mainfile(filepath=fp)
        scene = bpy.context.scene
        root_c = ensure_collection("COLLECTION_%s" % name.upper())
        env_c = ensure_collection("ENV_%s" % name.upper(), root_c)
        rig_c = ensure_collection("RIG_%s" % name.upper(), root_c)
        made = moved = 0
        suggestions = []
        for coll in list(bpy.data.collections):
            if coll.name.startswith(("COLLECTION_", "ENV_", "RIG_")):
                continue
            for obj in list(coll.objects):
                kind = classify(obj)
                dst = {"CHAR": root_c, "ENV": env_c, "RIG": rig_c}[kind]
                if dst not in obj.users_collection:
                    dst.objects.link(obj)
                    made += 1
                for c in list(obj.users_collection):
                    if c != dst:
                        c.objects.unlink(obj)
                        moved += 1
                suggestions.append({"stage": stage, "object": obj.name,
                                    "collection": dst.name})
        if suggestions:
            os.makedirs(out, exist_ok=True)
            out_path = os.path.join(out, "naming_suggestions_%s.json" % stage)
            with open(out_path, "w", encoding="utf-8") as f:
                json.dump(suggestions, f, ensure_ascii=False, indent=2)
        bpy.ops.wm.save_as_mainfile(filepath=fp)
        log("STAGE %s linked=%d moved=%d naming=%d" % (stage, made, moved,
                                                       len(suggestions)))
        return {"stage": stage, "status": "ok", "linked": made,
                "moved": moved, "naming": len(suggestions)}
    except Exception as e:
        log("STAGE %s FAIL %s" % (stage, e))
        return {"stage": stage, "status": "fail", "file": fp,
                "error": str(e)}


def _parse_args(argv=None):
    if argv is None:
        argv = list(sys.argv)
        argv = argv[argv.index("--") + 1:] if "--" in argv else []
    else:
        argv = list(argv)
        if "--" in argv:
            argv = argv[argv.index("--") + 1:]
    ap = argparse.ArgumentParser(description="s05 集合层级归位")
    ap.add_argument("--root", default=None, help="workflow 根目录")
    ap.add_argument("--stage", action="append", choices=STAGES, default=None,
                    help="仅处理指定阶段（可重复）")
    ap.add_argument("--out-dir", default=None, help="命名建议输出目录")
    return ap.parse_args(argv)


def main(argv=None):
    args = _parse_args(argv)
    root = args.root or WF
    out = args.out_dir or OUT_DIR
    if not os.path.isdir(root):
        log("ERROR workflow 根不存在: %s" % root)
        return 1
    stages = args.stage or list(STAGES)
    results = [enforce_stage(s, root, out) for s in stages]
    if args.stage:
        for r in results:
            if r["status"] == "skip":
                r["status"] = "fail"
                r["error"] = "requested stage missing"
    ok = [r for r in results if r["status"] == "ok"]
    failed = [r for r in results if r["status"] == "fail"]
    log("SUMMARY stages=%d ok=%d skipped=%d failed=%d"
        % (len(results), len(ok),
           sum(1 for r in results if r["status"] == "skip"), len(failed)))
    if failed or not ok:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

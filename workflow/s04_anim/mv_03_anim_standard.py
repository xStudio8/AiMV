# -*- coding: utf-8 -*-
"""03 角色动画标准化：动作资产库清单 + NLA 组织 + 节拍标记（5.3 无头）。

规范阶段 03 交付物：镜头动作序列、口型/表情（NLA/动作库/音频驱动）。
坑位（已验证）：action_slot 无 .name；libraries.load 字符串元素。
用法：blender5.3 -b --factory-startup --python mv_03_anim_standard.py -- \
  [--anim-dir <path>] [--motion <path>] [--out-dir <path>]
"""
import argparse
import bpy
import json
import os
import sys
import time

# 目录重组: 自举上级目录进 sys.path (contract 在 MV 根)
_sys = sys
_sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))

from contract.paths import ASSETS, SAVED_MV

ANIM_DIR = os.path.join(
    ASSETS, "mv", "workflow", "04_Anim",
    "CH_SK_Natasha_Baseball_Idle", "Animations")
MOTION = os.path.join(ANIM_DIR, "MV_03_Animation_Natasha.blend")
OUT_DIR = os.path.join(SAVED_MV, "Log", time.strftime("%Y%m%d"), "s04_anim")
CAT_KEYS = {
    "dance": "舞蹈", "idle": "待机", "walk": "行走", "run": "奔跑",
    "attack": "战斗", "jump": "跳跃", "turn": "转身", "wave": "挥手",
    "sit": "坐", "sword": "持械", "bow": "鞠躬", "clap": "鼓掌",
}


def log(m):
    print("[A3] %s" % m, flush=True)


def build_library_index(anim_dir, out_dir):
    """扫描动作 .blend 生成分类清单，产物只写 out_dir。"""
    idx = []
    for f in sorted(os.listdir(anim_dir)):
        if not f.endswith(".blend"):
            continue
        name = f[:-6]
        low = name.lower()
        cat = next((v for k, v in CAT_KEYS.items() if k in low), "其他")
        idx.append({"action": name, "file": f, "category": cat})
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, "action_library.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(idx, f, ensure_ascii=False, indent=2)
    return idx, out


def _blender_args():
    argv = sys.argv[1:]
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    return argv


def main(argv=None):
    ap = argparse.ArgumentParser(description="s04 动画标准化")
    ap.add_argument("--anim-dir", default=ANIM_DIR)
    ap.add_argument("--motion", default=MOTION)
    ap.add_argument("--out-dir", default=OUT_DIR)
    args = ap.parse_args(argv or [])

    if not os.path.isdir(args.anim_dir):
        log("FAIL 缺少动画库目录: %s" % args.anim_dir)
        return 1
    if not os.path.isfile(args.motion):
        log("FAIL 缺少 motion 产物: %s" % args.motion)
        return 1

    idx, idx_fp = build_library_index(args.anim_dir, args.out_dir)
    cats = {}
    for e in idx:
        cats[e["category"]] = cats.get(e["category"], 0) + 1
    log("动作库清单 %d 个（%s）→ %s"
        % (len(idx), ",".join("%s=%d" % kv for kv in sorted(cats.items())),
           os.path.basename(idx_fp)))

    bpy.ops.wm.open_mainfile(filepath=args.motion)
    sc = bpy.context.scene
    arm = max((o for o in bpy.data.objects if o.type == "ARMATURE"),
              key=lambda o: len(o.data.bones), default=None)
    n_tracks = 0
    if arm and arm.animation_data and arm.animation_data.action:
        act = arm.animation_data.action
        tr = arm.animation_data.nla_tracks.new()
        tr.name = "RM_" + act.name
        strip = tr.strips.new(act.name, int(sc.frame_start), act)
        if len(getattr(act, "slots", [])) and hasattr(strip, "action_slot"):
            strip.action_slot = act.slots[0]
        n_tracks = len(arm.animation_data.nla_tracks)
        log("NLA track=%s strip=%s" % (tr.name, strip.name))
    else:
        log("WARN 无动作实例，跳过 NLA")

    # 节拍标记框架（120BPM 假设 @30fps → 每 15 帧一拍）
    for m in list(sc.timeline_markers):
        if m.name.startswith("beat_"):
            sc.timeline_markers.remove(m)
    for i in range(8):
        sc.timeline_markers.new("beat_%03d" % (i + 1), frame=1 + i * 15)
    n_markers = len([m for m in sc.timeline_markers
                     if m.name.startswith("beat_")])

    out = os.path.join(os.path.dirname(args.motion),
                       "MV_03_Animation_Natasha.blend")
    bpy.ops.wm.save_as_mainfile(filepath=out, compress=True)
    report = {"actions": len(idx), "categories": cats,
              "nla_tracks": n_tracks, "markers": n_markers,
              "baseline": out}
    os.makedirs(args.out_dir, exist_ok=True)
    with open(os.path.join(args.out_dir, "mv_03_anim_audit.json"), "w",
              encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    log("SUMMARY actions=%d nla_tracks=%d markers=%d baseline=%s"
        % (len(idx), n_tracks, n_markers, os.path.basename(out)))
    return 0


if __name__ == "__main__":
    sys.exit(main(_blender_args()))

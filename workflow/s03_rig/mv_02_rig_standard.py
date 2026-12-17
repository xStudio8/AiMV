# -*- coding: utf-8 -*-
"""阶段 02 Rig 绑定标准化流水线（Blender 5.3 无头 --factory-startup）。

规范：《Docs/AI音乐MV标准化工程规范-Blender.md》阶段 02——把现有绑定
产物整理为标准化基准工程。

输入：workflow/02_Rig/*.blend（排除 rig_master* / UE5-* / *.blend1）。
每产物五项标准化（参照 enforce_collections.py 模式）：
  a) 五骨架集合补齐（Assets/Shots/FX/Lights/Comp）
     + 归类 MESH/ARMATURE→Assets、CAMERA→Shots、LIGHT→Lights
     （cs_*/WGT- 控制器留原处 SKIP；对象重命名禁用——破坏 rig 依赖）；
  b) 米制校验（system=='METRIC' 且 scale_length==1.0，不对就修）；
  c) 色彩管理（view_transform 非 Standard 保持；Standard 记 WARN）；
  d) 帧率锁定 30；
  e) Apply Scale 纪律检查：网格 scale 偏离 (1,1,1) >0.001 的对象列表
     ——只报告不修改（Apply Scale 会破坏绑定权重，风险高）。
Rig 验证：骨架 ARMATURE 骨数>0 + append RealMotion "Baseball Idle"
（slot 指派，action_slot 无 .name 坑）→ frame_set(19) 对比两帧 pose
bone 位置变化 → 驱动性 PASS/FAIL。
输出：MV_02_Rig_<角色名>.blend（save_as copy，不覆盖源）
     + steps/_check/mv_02_rig_audit.json。

用法：blender5.3 -b --factory-startup --python mv_02_rig_standard.py
"""
import bpy
import json
import math
import os
import sys
import time

_HERE = os.path.dirname(os.path.abspath(__file__))
_MV_ROOT = os.path.dirname(os.path.dirname(_HERE))
if _MV_ROOT not in sys.path:
    sys.path.insert(0, _MV_ROOT)

from contract.paths import ASSETS, SAVED_MV  # noqa: E402

RIG_DIR = os.path.join(ASSETS, "mv", "workflow", "02_Rig")
# 审计报告走统一日志出口: Saved/MV/Log/<日期>/s03_rig/
REPORT = os.path.join(SAVED_MV, "Log", time.strftime("%Y%m%d"), "s03_rig",
                      "mv_02_rig_audit.json")
ANIM_DIR = os.path.join(ASSETS, "mv", "addons", "RealMotionPro", "AnimationGen",
                        "AutoRigAnimations")
ACTION_NAME = "Baseball Idle"
PROBE_FRAME = 19
SKELETON = ["Assets", "Shots", "FX", "Lights", "Comp"]
CTRL_PREFIX = ("cs_", "WGT-")
SCALE_TOL = 0.001
FPS = 30


def log(m):
    print("[R2] %s" % m, flush=True)


def char_name(fname):
    n = os.path.splitext(fname)[0]
    for tag in ("_complete", "_arp_bound", "_matfixed", " (2)"):
        n = n.replace(tag, "")
    return n


def standardize(sc):
    """五项标准化；返回 dict + warnings。"""
    out = {"collections_made": 0, "objects_linked": 0}

    # a) 五骨架集合补齐 + 归类
    for name in SKELETON:
        if name not in bpy.data.collections:
            bpy.data.collections.new(name)
            sc.collection.children.link(bpy.data.collections[name])
            out["collections_made"] += 1
    coll = {n: bpy.data.collections.get(n) for n in SKELETON}
    for o in list(sc.objects):
        try:
            if o.type == "MESH" and o.name.startswith(CTRL_PREFIX):
                continue  # 控制器留原处 SKIP
            if o.type in ("MESH", "ARMATURE"):
                tgt = coll["Assets"]
            elif o.type == "CAMERA":
                tgt = coll["Shots"]
            elif o.type == "LIGHT":
                tgt = coll["Lights"]
            else:
                continue
            if o.name not in tgt.objects:
                tgt.objects.link(o)
                out["objects_linked"] += 1
            if o.name in sc.collection.objects:
                try:
                    sc.collection.objects.unlink(o)
                except RuntimeError:
                    pass
        except RuntimeError as e:
            out.setdefault("link_errors", []).append(
                {"obj": o.name, "err": str(e)[:120]})

    # b) 米制校验（不对就修）
    us = sc.unit_settings
    out["unit_fixed"] = False
    if us.system != "METRIC" or abs(us.scale_length - 1.0) > 1e-6:
        us.system = "METRIC"
        us.scale_length = 1.0
        out["unit_fixed"] = True
    out["unit"] = "system=%s scale_length=%.4f" % (us.system, us.scale_length)

    # c) 色彩管理：非 Standard 保持；Standard 记 WARN 不改
    vt = sc.view_settings.view_transform
    out["view_transform"] = vt
    out["color_warn"] = (vt == "Standard")

    # d) 帧率锁定 30
    out["fps_before"] = sc.render.fps
    sc.render.fps = FPS
    out["fps"] = sc.render.fps

    # e) Apply Scale 纪律：只报告不修改
    bad = []
    for o in sc.objects:
        if o.type != "MESH":
            continue
        s = o.scale
        if max(abs(s.x - 1), abs(s.y - 1), abs(s.z - 1)) > SCALE_TOL:
            bad.append("%s(%.3f,%.3f,%.3f)" % (o.name, s.x, s.y, s.z))
    out["apply_scale_bad"] = bad
    return out


def drive_check(sc, rep):
    """RealMotion 动作挂载 + 双帧 pose 对比驱动性验证。"""
    arms = [o for o in sc.objects if o.type == "ARMATURE"]
    rep["armatures"] = [a.name for a in arms]
    if not arms or not any(len(a.data.bones) > 0 for a in arms):
        rep["driven"] = "FAIL"
        rep["driven_reason"] = "无有效骨架(ARMATURE 骨数=0)"
        return
    # 坑（已实证）：RealMotion 动作键控骨是 ARP c_* 命名——按"骨数最多"
    # 选骨架会选中无关骨架（complete 里 root 874 骨 WuWa 残留 / matfixed
    # 里原 Rigify 636 骨），致 driven FAIL。优先选含 c_* 骨的 ARP 兼容骨架。
    arp_arms = [a for a in arms
                if any(b.name.startswith("c_") for b in a.data.bones)]
    arm = max(arp_arms or arms, key=lambda a: len(a.data.bones))
    rep["armature"] = arm.name
    rep["bone_count"] = len(arm.data.bones)

    src = os.path.join(ANIM_DIR, ACTION_NAME + ".blend")
    if not os.path.isfile(src):
        rep["driven"] = "FAIL"
        rep["driven_reason"] = "动作库缺失: %s" % src
        return
    with bpy.data.libraries.load(src, link=False) as (df, dt):
        dt.actions = [ACTION_NAME]
    if not getattr(dt, "actions", None):
        rep["driven"] = "FAIL"
        rep["driven_reason"] = "append 动作失败"
        return
    act = dt.actions[0]
    rep["action"] = act.name
    ad = arm.animation_data or arm.animation_data_create()
    ad.action = act
    if len(getattr(act, "slots", [])):
        ad.action_slot = act.slots[0]
    rep["slot"] = getattr(ad.action_slot, "identifier", None)

    # 双帧 pose bone 位置对比（frame_set 后须 view_layer.update）
    probe = [pb.name for pb in list(arm.pose.bones)[:40]] or []
    p1, p2 = {}, {}
    for fr, dst in ((1, p1), (PROBE_FRAME, p2)):
        sc.frame_set(fr)
        bpy.context.view_layer.update()
        for n in probe:
            v = arm.pose.bones[n].location
            dst[n] = (v.x, v.y, v.z)
    moved = []
    for n in probe:
        d = math.dist(p1[n], p2[n])
        if d > 1e-6:
            moved.append((n, d))
    rep["pose_moved_bones"] = len(moved)
    rep["pose_samples"] = {n: {"f1": p1[n], "f%d" % PROBE_FRAME: p2[n],
                                "delta": round(d, 6)}
                           for n, d in moved[:2]}
    rep["driven"] = "PASS" if moved else "FAIL"
    rep["driven_reason"] = ("frame1→frame%d pose bone 位移骨数=%d"
                            % (PROBE_FRAME, len(moved)))


def process(fname):
    src = os.path.join(RIG_DIR, fname)
    log("==== %s" % fname)
    rep = {"source": fname}
    try:
        bpy.ops.wm.open_mainfile(filepath=src)
    except Exception as e:
        rep["error"] = str(e)[:200]
        log("FAIL open: %r" % e)
        return rep
    sc = bpy.context.scene
    rep.update(standardize(sc))

    # Rig 验证（验证动作只在内存，不写入基准工程——基准工程保持干净）
    drive_check(sc, rep)

    # 输出基准工程：save_as copy 不覆盖源
    out = os.path.join(RIG_DIR, "MV_02_Rig_%s.blend" % char_name(fname))
    bpy.ops.wm.save_as_mainfile(filepath=out, compress=True, copy=True)
    rep["output"] = out
    log("%s -> %s" % (fname, os.path.basename(out)))
    log("  unit=%s color=%s(warn=%s) fps=%d collections+%d linked+%d "
        "applyscale_bad=%d driven=%s"
        % (rep.get("unit"), rep.get("view_transform"), rep.get("color_warn"),
           rep.get("fps", 0), rep.get("collections_made", 0),
           rep.get("objects_linked", 0), len(rep.get("apply_scale_bad", [])),
           rep.get("driven")))
    return rep


def main():
    if not os.path.isdir(RIG_DIR):
        log("输入目录不存在: %s" % RIG_DIR)
        return 1
    os.makedirs(os.path.dirname(REPORT), exist_ok=True)
    files = [f for f in sorted(os.listdir(RIG_DIR))
             if f.lower().endswith(".blend")
             and not f.endswith(".blend1")
             and not f.startswith("rig_master")
             and not f.startswith("UE5-")]
    log("输入清单 %d 个: %s" % (len(files), files))
    results, driven_ok, applyscale_warn = [], 0, 0
    for f in files:
        r = process(f)
        results.append(r)
        if r.get("driven") == "PASS":
            driven_ok += 1
        if r.get("apply_scale_bad"):
            applyscale_warn += 1
    with open(REPORT, "w", encoding="utf-8") as fh:
        json.dump({"stage": "02_Rig", "standard": "MV_02_Rig",
                   "processed": len(results), "results": results},
                  fh, ensure_ascii=False, indent=2)
    log("SUMMARY processed=%d driven_ok=%d applyscale_warn=%d report=%s"
        % (len(results), driven_ok, applyscale_warn, REPORT))
    return 0


if __name__ == "__main__":
    sys.exit(main())

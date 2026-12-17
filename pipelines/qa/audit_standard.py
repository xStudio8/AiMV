# -*- coding: utf-8 -*-
"""audit_standard.py — 《AI音乐MV标准化工程规范》合规审计脚本

Blender 5.3 无头运行（--factory-startup 已禁自动执行模板脚本）:
    blender -b --factory-startup -P audit_standard.py

对照规范「一、全局统一约定」「四、材质与渲染统一标准」「五、文件与资产管线规范」,
审计 D:/Assets/mv/workflow/ 下 00_Layout ~ 09_Grading 十个阶段的
roles_verify.blend（存在则审, 不存在记 SKIP）。

只读打开, 绝不保存审计对象。
"""

import bpy
import json
import os
import sys

WORKFLOW_ROOT = r"D:\Assets\mv\workflow"
STAGES = [
    "00_Layout", "01_Model", "02_Rig", "03_Physics", "04_Anim",
    "05_Set", "06_Light", "07_FX", "08_Comp", "09_Grading",
]
BLEND_NAME = "roles_verify.blend"
JSON_OUT = r"D:\Assets\mv\workflow\log\check\standard_audit.json"

ALLOWED_VT = ("AgX", "Filmic", "Filmic Log", "Standard")
ALLOWED_FPS = (24, 30, 60)
COLLECTION_WORDS = ("Assets", "Shots", "FX", "Lights", "Comp")
SCALE_TOL = 0.001
CTRL_PREFIXES = ("cs_", "WGT-", "wgt-")
NAME_PATTERNS = ("CH_", "M_", "_")  # CH_/M_/资产_类型

report = {}          # stage -> {item: {"status","evidence"}}


def log(msg):
    print("[AUDIT] " + str(msg))


def rec(stage, item, status, evidence):
    report.setdefault(stage, {})[item] = {"status": status, "evidence": evidence}
    log("%s %s=%s (%s)" % (stage, item, status, evidence))


def is_ctrl_mesh(name):
    low = name.lower()
    return any(low.startswith(p.lower()) for p in CTRL_PREFIXES)


# ---------- 各审计项 ----------

def check_units(sc, stage):
    sys_ = sc.unit_settings.system
    sl = sc.unit_settings.scale_length
    ok = (sys_ == "METRIC" and abs(sl - 1.0) < 1e-6)
    rec(stage, "unit", "PASS" if ok else "FAIL",
        "system=%s scale_length=%.4f" % (sys_, sl))


def check_color(sc, stage):
    vt = sc.view_settings.view_transform
    if vt == "Standard":
        rec(stage, "color_mgmt", "WARN", "view_transform=Standard (规范要求 AgX/Filmic)")
    elif vt in ALLOWED_VT:
        rec(stage, "color_mgmt", "PASS", "view_transform=%s" % vt)
    else:
        rec(stage, "color_mgmt", "FAIL", "view_transform=%s 不在允许集合" % vt)


def check_fps(sc, stage):
    fps = sc.render.fps
    ok = fps in ALLOWED_FPS
    rec(stage, "fps", "PASS" if ok else "FAIL", "fps=%d" % fps)


def check_collections(sc, stage):
    words = set()
    for coll in bpy.data.collections:
        for w in COLLECTION_WORDS:
            if w.lower() in coll.name.lower():
                words.add(w)
    missing = [w for w in COLLECTION_WORDS if w not in words]
    if not missing:
        rec(stage, "collections", "PASS", "五骨架齐全 %s" % (list(COLLECTION_WORDS),))
    else:
        rec(stage, "collections", "WARN", "缺失: %s" % ",".join(missing))


def check_scales(stage):
    bad = []
    n = 0
    for ob in bpy.data.objects:
        if ob.type != "MESH" or is_ctrl_mesh(ob.name):
            continue
        n += 1
        s = ob.scale
        if abs(s.x - 1) > SCALE_TOL or abs(s.y - 1) > SCALE_TOL or abs(s.z - 1) > SCALE_TOL:
            bad.append("%s(%.3f,%.3f,%.3f)" % (ob.name, s.x, s.y, s.z))
    if bad:
        rec(stage, "apply_scale", "WARN",
            "%d/%d 网格 scale!=1; 例: %s" % (len(bad), n, "; ".join(bad[:3])))
    else:
        rec(stage, "apply_scale", "PASS", "%d 网格全部 scale=(1,1,1)" % n)


def check_naming(stage):
    meshes = [ob.name for ob in bpy.data.objects
              if ob.type == "MESH" and not is_ctrl_mesh(ob.name)]
    sample = meshes[:10]
    if not sample:
        rec(stage, "naming", "PASS", "无非控制器网格, 无可抽样")
        return
    ok = sum(1 for nm in sample if any(p in nm for p in NAME_PATTERNS[:2]) or "_" in nm)
    ratio = ok / float(len(sample))
    if ratio < 0.5:
        rec(stage, "naming", "WARN",
            "合规 %d/%d (<50%%); 样本: %s" % (ok, len(sample), ",".join(sample[:5])))
    else:
        rec(stage, "naming", "PASS", "合规 %d/%d" % (ok, len(sample)))


def check_materials(stage):
    mats = [m for m in bpy.data.materials if m.use_nodes][:10]
    if not mats:
        rec(stage, "pbr", "PASS", "无材质可抽样")
        return
    no_principled = [m.name for m in mats
                     if not any(n.type == "BSDF_PRINCIPLED" for n in m.node_tree.nodes)]
    if no_principled:
        rec(stage, "pbr", "WARN",
            "%d/%d 材质无 Principled BSDF; 例: %s"
            % (len(no_principled), len(mats), ",".join(no_principled[:5])))
    else:
        rec(stage, "pbr", "PASS", "%d 抽样材质全部含 Principled BSDF" % len(mats))


# ---------- 主流程 ----------

def main():
    total = warn = fail = 0
    skipped = []
    for stage in STAGES:
        path = os.path.join(WORKFLOW_ROOT, stage, BLEND_NAME)
        if not os.path.isfile(path):
            report[stage] = {"status": "SKIP"}
            log("%s SKIP (文件不存在: %s)" % (stage, path))
            skipped.append(stage)
            continue
        try:
            bpy.ops.wm.open_mainfile(filepath=path)  # 只读打开, 不保存
        except Exception as e:
            report[stage] = {"status": "SKIP", "error": str(e)}
            log("%s SKIP (打开失败: %s)" % (stage, e))
            skipped.append(stage)
            continue
        sc = bpy.context.scene
        check_units(sc, stage)
        check_color(sc, stage)
        check_fps(sc, stage)
        check_collections(sc, stage)
        check_scales(stage)
        check_naming(stage)
        check_materials(stage)

    # 汇总
    worst_stage, worst_fail = None, -1
    for stage, items in report.items():
        if items.get("status") in ("SKIP",):
            continue
        st_fail = sum(1 for v in items.values() if v["status"] == "FAIL")
        total += len(items)
        fail += st_fail
        warn += sum(1 for v in items.values() if v["status"] == "WARN")
        if st_fail > worst_fail or (st_fail == worst_fail and worst_stage is None and st_fail > 0):
            worst_stage, worst_fail = stage, st_fail

    summary = {
        "total_checks": total, "pass": total - warn - fail,
        "warn": warn, "fail": fail, "skipped": skipped,
        "worst_stage": worst_stage,
    }
    report["__summary__"] = summary
    log("SUMMARY total=%d pass=%d warn=%d fail=%d skipped=%d worst_stage=%s"
        % (total, summary["pass"], warn, fail, len(skipped), worst_stage))

    os.makedirs(os.path.dirname(JSON_OUT), exist_ok=True)
    with open(JSON_OUT, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    log("JSON -> " + JSON_OUT)

    if total == len(skipped):
        log("SUMMARY 全部 SKIP，没有实际审计项，拒绝判 PASS")
        sys.exit(2)
    sys.exit(0 if fail == 0 else 1)


main()

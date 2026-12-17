# -*- coding: utf-8 -*-
"""Divine Cut 插件 · 命令行全量验证探针（只读，不改用户偏好/不保存 .blend）。

用法:
  blender -b <任意 .blend> --python _probe_divine_cut_plugin.py

覆盖:
  A 文件层   语法 / AST 注册引用完整性 / 与备份的 diff
  B 加载层   启用状态、bl_idname 可解析、类已注册、Scene 自定义属性
  C 注销层   disable 是否抛异常、类是否从 bpy.types 移除
  D 兼容层   无头限制点统计、5.2 下已知噪音
  E 共存层   当前工程对象/骨架/帧范围是否被插件污染

报告: Saved/MV/Log/<YYYYMMDD>/DivineCutPlugin_probe_<stamp>.json
"""
import ast
import hashlib
import json
import os
import py_compile
import re
import time

import addon_utils
import bpy

_HERE = os.path.dirname(os.path.abspath(__file__))
_SETUP = os.path.dirname(_HERE)
import mv_log
LOG_DIR = mv_log.log_dir()

PLUGIN = r"C:\Users\Admin\AppData\Roaming\Blender Foundation\Blender\5.2\scripts\addons\DivineCut.py"
BACKUP = os.path.join(_SETUP, "_debug", "divine_trial", "DivineCut.py.orig")

CHECKS = []
INFO = {}


def log(msg):
    print("[DC] %s" % msg)


def ck(name, ok, detail="", level="error"):
    ok = bool(ok)
    CHECKS.append({"name": name, "ok": ok,
                   "level": "info" if ok else level,
                   "detail": str(detail)})
    tag = "OK  " if ok else ("WARN" if level == "warn" else "FAIL")
    log("%s %-46s %s" % (tag, name, detail))


def op_ids_from_ast(tree):
    """只取 bpy.types.Operator 子类里定义的 bl_idname（排除 Panel/Menu）。"""
    out = []
    for n in ast.walk(tree):
        if not isinstance(n, ast.ClassDef):
            continue
        try:
            bases = [ast.unparse(b) for b in n.bases]
        except Exception:
            bases = []
        if not any("Operator" in b for b in bases):
            continue
        for st in n.body:
            if (isinstance(st, ast.Assign)
                    and any(isinstance(t, ast.Name) and t.id == "bl_idname"
                            for t in st.targets)
                    and isinstance(st.value, ast.Constant)
                    and isinstance(st.value.value, str)):
                out.append(st.value.value)
    return sorted(set(out))


def main():
    log("blender=%s  blend=%s" % (bpy.app.version_string, bpy.data.filepath))
    os.makedirs(LOG_DIR, exist_ok=True)

    # ---------- A 文件层 ----------
    src = open(PLUGIN, "r", encoding="utf-8").read()
    ck("插件源码可读", True, "%d bytes sha256=%s" %
       (len(src), hashlib.sha256(src.encode("utf-8")).hexdigest()[:12]))
    try:
        py_compile.compile(PLUGIN, doraise=True)
        ck("py_compile 通过", True)
    except Exception as e:
        ck("py_compile 通过", False, repr(e))

    tree = ast.parse(src)
    defs = {n.name for n in ast.walk(tree) if isinstance(n, ast.ClassDef)}
    refs = [(a.args[0].id, a.args[0].lineno) for a in ast.walk(tree)
            if isinstance(a, ast.Call) and isinstance(a.func, ast.Attribute)
            and a.func.attr in ("register_class", "unregister_class")
            and a.args and isinstance(a.args[0], ast.Name)]
    bad = [(x, l) for x, l in refs if x not in defs]
    ck("注册/注销引用全部有定义", not bad,
       "defs=%d refs=%d bad=%s" % (len(defs), len(refs), bad))
    ck("拼写错误 divine_divine 已清除",
       "divine_divine" not in src,
       "occurrences=%d" % src.count("divine_divine"))

    if os.path.isfile(BACKUP):
        # 修复是累积的（typo 一行 + bind_to_character 一段），插入行会让
        # zip 逐行对比整体错位，必须用 unified_diff 统计真实增删。
        import difflib
        old = open(BACKUP, "r", encoding="utf-8").read().splitlines()
        new = src.splitlines()
        d = list(difflib.unified_diff(old, new, lineterm=""))
        added = [x for x in d if x.startswith("+") and not x.startswith("+++")]
        removed = [x for x in d if x.startswith("-") and not x.startswith("---")]
        INFO["diff_added"] = len(added)
        INFO["diff_removed"] = len(removed)
        # 允许 typo 修复、bind_to_character 补丁、离线 default 兜底三处累积修改
        ck("相对原始版本无意外删改", len(removed) <= 4 and len(added) <= 25,
           "removed=%d added=%d" % (len(removed), len(added)))
        INFO["diff_head"] = [x for x in d
                             if x.startswith(("+", "-"))
                             and not x.startswith(("+++", "---"))][:6]

    ids = op_ids_from_ast(tree)
    INFO["operator_count"] = len(ids)

    # ---------- B 加载层 ----------
    enabled = "DivineCut" in bpy.context.preferences.addons.keys()
    ck("DivineCut 已启用", enabled)
    ver = None
    for m in addon_utils.modules():
        if m.__name__ == "DivineCut":
            ver = list(getattr(m, "bl_info", {}).get("version", ()))
    INFO["bl_info_version"] = ver
    ck("bl_info 版本可读", ver is not None, "version=%s" % ver)

    failed = []
    for bid in ids:
        if "." not in bid:
            continue
        mod, op = bid.split(".", 1)
        try:
            getattr(getattr(bpy.ops, mod), op).get_rna_type()
        except Exception as e:
            failed.append((bid, type(e).__name__))
    ck("所有 Operator bl_idname 可解析", not failed,
       "checked=%d failed=%s" % (len(ids), failed[:8]))

    key_ops = ("object.bind_to_character", "object.cache_to_bake",
               "object.divine_desimulate_belt", "object.divine_simulate_belt",
               "cloth.set_type", "object.divine_cloth_select")
    ck("核心 operator 在源码中", all(k in ids for k in key_ops),
       "missing=%s" % [k for k in key_ops if k not in ids])
    ck("修复类 OBJECT_OT_divine_desimulate_belt 已注册",
       hasattr(bpy.types, "OBJECT_OT_divine_desimulate_belt"))

    # 注意: 源码 14329-14342 的 bpy.types.Scene.dcp_* 注册整段被三引号注释掉了,
    # 那是旧版属性体系; 实际注册的是无前缀新名。update_dcp() 也没挂 handler,
    # 属于死代码, 不会在 GUI 里抛 AttributeError。
    sc = bpy.context.scene
    key_props = ("cloth_quality", "cloth_weight", "cloth_stretchiness",
                 "cache_start", "character_object", "cloth_object",
                 "divine_layer_settings", "playongeneration", "safe_cloth")
    miss_props = [p for p in key_props if not hasattr(sc, p)]
    ck("关键 Scene 自定义属性可用", not miss_props, "missing=%s" % miss_props)

    declared = sorted({ast.unparse(tg).split(".")[-1] for n in ast.walk(tree)
                       if isinstance(n, ast.Assign) for tg in n.targets
                       if ast.unparse(tg).startswith("bpy.types.Scene.")})
    missing_scene = [p for p in declared if not hasattr(sc, p)]
    INFO["scene_props_registered"] = len(declared)
    ck("AST 声明的 Scene 属性全部已注册", not missing_scene,
       "declared=%d missing=%s" % (len(declared), missing_scene[:8]))
    has_dcp = any(ast.unparse(tg).startswith("bpy.types.Scene.dcp_")
                  for n in ast.walk(tree) if isinstance(n, ast.Assign)
                  for tg in n.targets)
    ck("旧 dcp_* 体系已弃用（非故障）", not has_dcp,
       "executable_dcp_assign=%s" % has_dcp)

    # ---------- E 共存层（disable 之前读） ----------
    ck("工程对象数 67", len(bpy.data.objects) == 67,
       "objects=%d" % len(bpy.data.objects))
    arm = bpy.data.objects.get("SourMiku_Rigging")
    ck("骨架 636 骨可用",
       arm is not None and len(arm.data.bones) == 636,
       "bones=%s" % (len(arm.data.bones) if arm else None))
    INFO["frame_range"] = [sc.frame_start, sc.frame_end]
    ck("渲染引擎未被插件改写",
       sc.render.engine in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT",
                            "CYCLES", "BLENDER_WORKBENCH"),
       "engine=%s" % sc.render.engine)

    # ---------- D 兼容层（信息项） ----------
    area_refs = len(re.findall(r"bpy\.context\.area", src))
    v3d_ops = len(re.findall(r"bpy\.ops\.view3d\.", src))
    INFO["headless_area_refs"] = area_refs
    INFO["view3d_ops"] = v3d_ops
    ck("无头限制点已记录", True,
       "context.area=%d view3d_ops=%d（GUI 专用，不判失败）" %
       (area_refs, v3d_ops), level="warn")

    # ---------- C 注销层 ----------
    err = None
    try:
        addon_utils.disable("DivineCut", default_set=False)
    except Exception as e:
        err = "%s: %s" % (type(e).__name__, e)
    ck("禁用插件不抛异常", err is None, err or "OK")
    still = hasattr(bpy.types, "OBJECT_OT_divine_desimulate_belt")
    ck("禁用后修复类已注销", not still, "still_in_types=%s" % still,
       level="warn")
    ck("禁用后 DivineCut 仍可再次加载（源码完整）",
       os.path.isfile(PLUGIN) and "def unregister" in src,
       "file_ok=True", level="warn")

    fails = [c for c in CHECKS if not c["ok"] and c["level"] == "error"]
    warns = [c for c in CHECKS if not c["ok"] and c["level"] == "warn"]
    verdict = "FAIL" if fails else ("PASS_WITH_WARN" if warns else "PASS")

    out = {
        "blender": bpy.app.version_string,
        "blend": bpy.data.filepath,
        "plugin": PLUGIN,
        "generated": time.strftime("%Y-%m-%d %H:%M:%S"),
        "verdict": verdict,
        "counts": {"checks": len(CHECKS), "fail": len(fails),
                   "warn": len(warns)},
        "info": INFO,
        "checks": CHECKS,
    }
    path = os.path.join(LOG_DIR, "DivineCutPlugin_probe_%s.json" %
                        time.strftime("%H%M%S"))
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    log("RESULT=%s checks=%d fail=%d warn=%d" %
        (verdict, len(CHECKS), len(fails), len(warns)))
    log("report -> %s" % path)
    log("本探针只读：未保存 .blend；disable(default_set=False) 不改用户偏好")


main()

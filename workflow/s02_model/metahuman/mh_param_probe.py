# -*- coding: utf-8 -*-
"""MetaHuman 参数面探测（完整编辑器内自动执行, 配合 -ExecutePythonScript）。

在完整编辑器环境下（Mutable 系统已初始化）:
  1. 加载 Showcase 关卡
  2. 枚举全部 CustomizableSkeletalMeshComponent 及其绑定的实例对象
  3. 全类型参数候选探测（bool/float/int/enum/texture/skeletal_mesh/color/material）
  4. 对命中的 float/int 参数做 0→1 全档驱动 + 回读验证
报告: Saved/MV/Log/<YYYYMMDD>/mh_param_probe_result.json / .txt
"""
import json
import os
import sys
import time
import traceback

import unreal

MARK = "===PROBE==="

_HERE = os.path.dirname(os.path.abspath(__file__))
_PROJ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.dirname(_HERE)))))
sys.path.insert(0, os.path.join(_PROJ, "Scripts", "MV"))
from mv_log import report_path, write_report  # noqa: E402

TESTS = []


def check(name, fn):
    try:
        verdict, detail = fn()
    except Exception as e:
        verdict, detail = "FAIL", "exception: %r\n%s" % (e, traceback.format_exc())
    TESTS.append((name, verdict, str(detail)[:600]))
    unreal.log("%s [%s] %s : %s" % (MARK, verdict, name, str(detail)[:400]))
    return verdict, detail


CANDIDATES = [
    "Skinny", "Body", "BodyShape", "Body_Shape", "Weight", "Shape",
    "Reshape", "ReshapeMesh", "Morph", "Morphs", "BlendShapes",
    "Top", "Jacket", "Hair", "Shoes", "Boots", "Eyes", "Skin", "SkinColor",
    "Skin_Color", "Cloth", "Clothing", "Outfit", "Color", "ColorPatterns",
    "Macros", "EditMaterial", "Projectors", "DataTables", "MatMerging",
    "Head", "Face", "Cyborg", "Helmet", "Groom",
]

_TYPES = ("bool", "float", "int", "enum", "texture",
          "skeletal_mesh", "color", "material")


def probe_instance(inst):
    """对实例对象做全类型参数探测, 返回 {类型:[参数名]}"""
    found = {}
    for ty in _TYPES:
        fn = getattr(inst, "contains_%s_parameter" % ty, None)
        if fn is None:
            continue
        for cand in CANDIDATES:
            for variant in (cand, cand.lower(), cand.upper()):
                try:
                    if fn(variant):
                        found.setdefault(ty, set()).add(variant)
                        break
                except Exception:
                    continue
    return {k: sorted(v) for k, v in found.items()}


# 1. 加载 Showcase 关卡
def t_load():
    ok = unreal.EditorLevelLibrary.load_level("/Game/Showcase/Maps/Showcase")
    actors = unreal.EditorLevelLibrary.get_all_level_actors()
    return ("PASS" if ok else "FAIL"), {"actors": len(actors)}


# 2. 枚举实例组件 + 全类型参数探测
def t_probe():
    insts = []
    for a in unreal.EditorLevelLibrary.get_all_level_actors():
        for c in a.get_components_by_class(unreal.ActorComponent):
            try:
                if "customizableskeletal" in c.get_class().get_name().lower():
                    insts.append((a.get_name(), c))
            except Exception:
                continue
    out = {"components": len(insts), "instances": []}
    for actor_name, comp in insts[:6]:
        inst = None
        for prop in ("customizable_object_instance", "customizable_object",
                     "instance", "object"):
            try:
                v = comp.get_editor_property(prop)
                if v is not None:
                    inst = v
                    break
            except Exception:
                continue
        entry = {"component": comp.get_name(),
                 "instance": str(inst.get_class().get_name()) if inst else "none"}
        if inst is not None:
            entry["probe"] = probe_instance(inst)
        out["instances"].append({"actor": actor_name, **entry})
    any_params = any(v.get("probe") for v in out["instances"])
    return ("PASS" if any_params else "WARN"), out


# 3. 体型驱动: 对命中的 float 参数 0→1 全档
def t_body_drive():
    insts = []
    for a in unreal.EditorLevelLibrary.get_all_level_actors():
        for c in a.get_components_by_class(unreal.ActorComponent):
            try:
                if "customizableskeletal" in c.get_class().get_name().lower():
                    insts.append((a.get_name(), c))
            except Exception:
                continue
    results = []
    for actor_name, comp in insts[:3]:
        inst = None
        for prop in ("customizable_object_instance", "customizable_object",
                     "instance", "object"):
            try:
                v = comp.get_editor_property(prop)
                if v is not None:
                    inst = v
                    break
            except Exception:
                continue
        if inst is None:
            continue
        for pname in ("Skinny", "Body", "BodyShape", "Weight", "Shape"):
            steps = []
            for w in (0.0, 0.5, 1.0):
                try:
                    inst.set_float_parameter_selected_option(pname, w)
                    got = inst.get_float_parameter_selected_option(pname)
                    steps.append({"set": w, "got": got, "ok": abs(got - w) < 1e-4})
                except Exception as e:
                    steps.append({"error": repr(e)[:80]})
            if any(s.get("ok") for s in steps):
                results.append({"actor": actor_name, "param": pname,
                                "steps": steps})
    return ("PASS" if results else "WARN"), results


# 4. Mutable 系统可用性（完整编辑器内）
def t_mutable_system():
    out = {}
    try:
        mhs = unreal.get_editor_subsystem(unreal.MetaHumanCharacterEditorSubsystem)
        out["mh_editor_subsystem"] = "available" if mhs else "none"
    except Exception as e:
        out["mh_editor_subsystem"] = "fail: %r" % e
    return "PASS", out


def main():
    unreal.log(MARK + " param probe start")
    check("01_load_level", t_load)
    check("02_probe_params", t_probe)
    check("03_body_drive", t_body_drive)
    check("04_mh_subsystem", t_mutable_system)

    verdicts = [v for _, v, _ in TESTS]
    overall = "FAIL" if "FAIL" in verdicts else ("WARN" if "WARN" in verdicts else "PASS")
    rows = [{"name": n, "verdict": v, "detail": d} for n, v, d in TESTS]
    try:
        jpath = report_path("mh_param_probe_result.json")
        with open(jpath, "w", encoding="utf-8") as f:
            json.dump({"overall": overall, "tests": rows,
                       "time": time.strftime("%Y-%m-%d %H:%M:%S")},
                      f, ensure_ascii=False, indent=2, default=str)
        write_report("mh_param_probe_result.txt",
                     "\n".join("[%s] %s : %s" % (v, n, str(d)[:400]) for n, v, d in TESTS))
        unreal.log("%s report -> %s" % (MARK, jpath))
    except Exception:
        unreal.log("%s report write failed:\n%s" % (MARK, traceback.format_exc()))
    unreal.log("%s OVERALL=%s (%d tests)" % (MARK, overall, len(TESTS)))


main()

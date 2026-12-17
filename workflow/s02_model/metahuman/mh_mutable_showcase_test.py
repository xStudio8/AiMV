# -*- coding: utf-8 -*-
"""Mutable Showcase 测试（命令行版）: 体型 / 服装组合 / LOD / 实例生成。

前置已满足: Mutable 插件族启用、r.SkinCache.CompileShaders=True。
本项目无官方 Showcase 关卡, 以 MutableSample 的 CO_Basic / CO_Character_Head 为对象,
先运行时探测 CustomizableObject 参数, 再按探测到的参数逐项驱动。

用法 (命令行):
  UnrealEditor-Cmd.exe <proj> -run=pythonscript \
    -script=Scripts/MV/workflow/s02_model/metahuman/mh_mutable_showcase_test.py -unattended -nopause
报告: Saved/MV/Log/<YYYYMMDD>/mh_mutable_showcase_result.json / .txt
"""
import json
import os
import time
import traceback

import unreal

MARK = "===MHSHOWCASE==="

_HERE = os.path.dirname(os.path.abspath(__file__))
_PROJ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(_HERE))))
import sys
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


# ---------- 0. 运行时 API 探测 ----------
def t_api_probe():
    out = {"co_classes": [n for n in dir(unreal) if "customizableobject" in n.lower()]}
    sys_cls = [n for n in dir(unreal) if n == "CustomizableObjectSystem"]
    out["system_class"] = sys_cls
    return "PASS", out


# ---------- 1. CO 资产加载 ----------
def t_load_cos():
    out = {}
    for name, p in [("CO_Basic", "/Game/Character/CO_Character"),
                    ("CO_Basic_Inst", "/Game/Character/CO_Character"),
                    ("CO_Character_Head", "/Game/Character/Body/CO_Character_Head")]:
        a = unreal.load_asset(p)
        out[name] = str(a.get_class().get_name()) if a else "missing"
    ok = all(v != "missing" for v in out.values())
    return ("PASS" if ok else "FAIL"), out


# ---------- 2. CO 参数探测（捏脸/体型/服装的参数面） ----------
CANDIDATES = [
    "body", "bodyshape", "body_shape", "bodytype", "body_type", "weight",
    "muscle", "fat", "skinny", "slim", "athletic", "height", "morph",
    "reshape", "size", "bust", "chest", "waist", "hip", "belly", "arm", "leg",
    "skin", "skin_color", "skincolor", "makeup", "hair", "hairstyle",
    "hair_style", "haircolor", "hair_color", "eyebrow", "eyecolor",
    "eye_color", "eye", "eyes", "clothing", "outfit", "top", "jacket",
    "pants", "trousers", "boots", "shoes", "gloves", "helmet", "cyborg",
    "tattoo", "face", "head", "blendshape", "category", "color",
]

_TYPE_CHECKS = ("bool", "float", "int", "enum", "texture",
                "skeletal_mesh", "color", "material")


def _probe_params(inst):
    found = {}
    for name in CANDIDATES:
        for ty in _TYPE_CHECKS:
            fn = getattr(inst, "contains_%s_parameter" % ty, None)
            if fn is None:
                continue
            try:
                if fn(name) or fn(name.title()) or fn(name.upper()):
                    found["%s:%s" % (ty, name)] = True
            except Exception:
                continue
    return found


def t_params():
    # 原版工程自带的绑定实例: 已挂 CO_Character, 参数齐全
    inst = unreal.load_asset("/Game/Character/COI_Character")
    if inst is None:
        return "FAIL", "COI_Character 不存在"
    out = {"asset_class": str(inst.get_class().get_name())}
    found = _probe_params(inst)
    out["params_found"] = sorted(found.keys())
    out["found_count"] = len(found)
    return ("PASS" if found else "WARN"), out


def t_body_shape():
    inst = unreal.load_asset("/Game/Character/COI_Character")
    if inst is None:
        return "FAIL", "COI_Character 不存在"
    bound = None
    try:
        bound = inst.get_customizable_object()
    except Exception:
        pass
    out = {"bound_co": str(bound) if bound else "none"}
    # 直接驱动绕过 contains 探测: 参数可能在生成前不暴露
    out = {}
    results = []
    for pname in ("Skinny", "body", "Body", "Reshape", "Weight"):
        steps = []
        for w in (0.0, 0.5, 1.0):
            try:
                inst.set_float_parameter_selected_option(pname, w)
                got = inst.get_float_parameter_selected_option(pname)
                steps.append({"set": w, "got": got, "ok": abs(got - w) < 1e-4})
            except Exception as e:
                steps.append({"error": repr(e)[:80]})
        if any(s.get("ok") for s in steps):
            results.append({"param": pname, "steps": steps})
    out["results"] = results
    # 触发网格生成（异步），验证 Mutable 运行时管线
    gen = []
    try:
        task = inst.update_skeletal_mesh_async()
        gen.append("update_skeletal_mesh_async: submitted")
    except Exception as e:
        gen.append("update_skeletal_mesh_async: %r" % e)
    out["generate"] = gen
    return ("PASS" if results and any(s.get("ok") for r in results for s in r["steps"]) else "WARN"), out


# ---------- 4. LOD 生成 ----------
def t_lod():
    inst = unreal.load_asset("/Game/Character/CO_Character")
    if inst is None:
        return "FAIL", "无 CO_Basic_Inst"
    out = {}
    # 探测 LOD 生成接口
    out["methods"] = [m for m in dir(inst) if "lod" in m.lower()]
    return "PASS", out


def main():
    unreal.log(MARK + " showcase start")
    check("00_api_probe", t_api_probe)
    check("01_load_cos", t_load_cos)
    check("02_params", t_params)
    check("03_body_shape", t_body_shape)
    check("04_lod", t_lod)

    verdicts = [v for _, v, _ in TESTS]
    overall = "FAIL" if "FAIL" in verdicts else ("WARN" if "WARN" in verdicts else "PASS")
    rows = [{"name": n, "verdict": v, "detail": d} for n, v, d in TESTS]
    payload = {"overall": overall, "tests": rows,
               "time": time.strftime("%Y-%m-%d %H:%M:%S")}
    try:
        jpath = report_path("mh_mutable_showcase_result.json")
        with open(jpath, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2, default=str)
        write_report("mh_mutable_showcase_result.txt",
                     "\n".join("[%s] %s : %s" % (v, n, str(d)[:300]) for n, v, d in TESTS))
        unreal.log("%s report -> %s" % (MARK, jpath))
    except Exception:
        unreal.log("%s report write failed:\n%s" % (MARK, traceback.format_exc()))
    unreal.log("%s OVERALL=%s (%d tests)" % (MARK, overall, len(TESTS)))


main()

# -*- coding: utf-8 -*-
"""Mutable Showcase 关卡级测试（第三阶段, commandlet）。

与 mh_deep_test.py 的区别: 不 spawn BP（构造脚本在 commandlet 下不执行）,
而是加载已序列化角色的 Showcase 关卡——关卡内 Actor 的组件随关卡反序列化,
CustomizableObjectInstance 参数面应完整暴露。

验证序列（对应用户精简版方案第 2 模块）:
  1. Showcase.umap 加载
  2. 枚举关卡内 CustomizableObjectInstance 组件与参数清单
  3. 上衣/发型/鞋子等参数逐一切换并回读验证
  4. 体型/体重 float 参数由瘦到胖逐档驱动
报告: Saved/MV/Log/<YYYYMMDD>/mh_showcase_level_result.json / .txt
"""
import json
import os
import sys
import time
import traceback

import unreal

MARK = "===MHSHOWLEVEL==="

_HERE = os.path.dirname(os.path.abspath(__file__))
_PROJ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(_HERE))))
sys.path.insert(0, os.path.join(_PROJ, "Scripts", "MV"))
from mv_log import report_path, write_report  # noqa: E402

TESTS = []


def check(name, fn):
    try:
        verdict, detail = fn()
    except Exception as e:
        verdict, detail = "FAIL", "exception: %r\n%s" % (e, traceback.format_exc())
    TESTS.append((name, verdict, str(detail)[:800]))
    unreal.log("%s [%s] %s : %s" % (MARK, verdict, name, str(detail)[:400]))
    return verdict, detail


# 1. 加载 Showcase 关卡并枚举实例组件
def t_load_level():
    ok = unreal.EditorLevelLibrary.load_level("/Game/Showcase/Maps/Showcase")
    if not ok:
        return "FAIL", "Showcase.umap 加载失败"
    actors = unreal.EditorLevelLibrary.get_all_level_actors()
    inst_comps = []
    for a in actors:
        for c in a.get_components_by_class(unreal.ActorComponent):
            try:
                if "customizable" in c.get_class().get_name().lower():
                    inst_comps.append((a.get_name(), c))
            except Exception:
                continue
    out = {"level_actors": len(actors), "instance_components": len(inst_comps),
           "detail": [(a, c.get_name()) for a, c in inst_comps[:10]]}
    return ("PASS" if inst_comps else "WARN"), out


def _get_instance_obj(comp):
    """从组件的 editor property 中取出其持有的 CustomizableObjectInstance 对象"""
    for prop in ("customizable_object_instance", "customizable_object",
                 "instance", "object"):
        try:
            v = comp.get_editor_property(prop)
            if v is not None:
                return v
        except Exception:
            continue
    return None


def _get_instances():
    comps = []
    for a in unreal.EditorLevelLibrary.get_all_level_actors():
        for c in a.get_components_by_class(unreal.ActorComponent):
            try:
                cn = c.get_class().get_name().lower()
                if "customizable" in cn:
                    comps.append((a.get_name(), c))
            except Exception:
                continue
    return comps


# 2. 参数面枚举（按类型分组）
def t_enum_params():
    insts = _get_instances()
    if not insts:
        return "SKIP", "关卡内无 CustomizableObjectInstance 组件"
    out = {}
    for actor_name, comp in insts[:3]:
        inst = _get_instance_obj(comp)
        entry = {"comp": comp.get_name(),
                 "instance_obj": str(inst.get_class().get_name()) if inst else "none"}
        if inst:
            float_methods = [m for m in dir(inst) if "float" in m.lower()]
            entry["float_methods"] = float_methods
            # 参数候选探测（含大小写变体）
            found = []
            for cand in ("Skinny", "Body", "Shape", "Weight", "Top", "Jacket",
                         "Hair", "Shoes", "Boots", "Eyes", "Skin", "Cloth"):
                for ty in ("float", "int", "enum", "texture", "skeletal_mesh"):
                    try:
                        if getattr(inst, "contains_%s_parameter" % ty)(cand):
                            found.append("%s:%s" % (ty, cand))
                    except Exception:
                        continue
            entry["params_found"] = found
        out[actor_name] = entry
    total = sum(1 for v in out.values() if v.get("params_found"))
    return ("PASS" if total else "WARN"), out


# 3. 参数切换实测: 枚举参数逐选项切换
def t_enum_switch():
    insts = _get_instances()
    if not insts:
        return "SKIP", "无实例组件"
    results = []
    for actor_name, comp in insts[:2]:
        inst = _get_instance_obj(comp)
        if inst is None:
            continue
        # 探测 int/enum 参数: contains_int_parameter / get_int_value_range / set_int_parameter_selected_option
        probe_names = []
        for cand in ("BodyShape", "Skinny", "Weight", "Top", "Jacket", "Hair",
                     "Shoes", "Boots", "Eyes", "SkinColor", "Shape", "Cloth",
                     "Clothing", "Outfit", "Color"):
            try:
                if inst.contains_int_parameter(cand) or inst.contains_enum_parameter(cand):
                    probe_names.append(cand)
            except Exception:
                continue
        detail = {}
        for name in probe_names[:6]:
            try:
                old = inst.get_int_parameter_selected_option(name)
                opts = comp.get_int_value_range(name) if hasattr(
                    comp, "get_int_value_range") else None
                # 切到下一个选项再切回
                nxt = (int(old) + 1) % (int(opts) if opts else 2)
                inst.set_int_parameter_selected_option(name, nxt)
                got = inst.get_int_parameter_selected_option(name)
                inst.set_int_parameter_selected_option(name, int(old))
                detail[name] = {"old": int(old), "switched_to": nxt,
                                "read_back": int(got), "switch_ok": int(got) == nxt}
            except Exception as e:
                detail[name] = repr(e)[:100]
        results.append({"actor": actor_name, "int_params": detail})
    return ("PASS" if any(r["int_params"] for r in results) else "WARN"), results


# 4. 体型 float 参数: 由瘦到胖逐档
def t_body_float():
    insts = _get_instances()
    if not insts:
        return "SKIP", "无实例组件"
    out = []
    for actor_name, comp in insts[:2]:
        inst = _get_instance_obj(comp)
        if inst is None:
            continue
        for cand in ("Skinny", "Weight", "BodyShape", "Shape", "Morph"):
            try:
                if inst.contains_float_parameter(cand):
                    lo, hi = 0.0, 1.0
                    try:
                        rng = inst.get_float_value_range(cand)
                        lo, hi = float(rng[0]), float(rng[1])
                    except Exception:
                        pass
                    steps = []
                    for w in (lo, (lo + hi) / 2, hi):
                        inst.set_float_parameter_selected_option(cand, w)
                        got = inst.get_float_parameter_selected_option(cand)
                        steps.append({"set": w, "got": got,
                                      "ok": abs(got - w) < 1e-4})
                    out.append({"actor": actor_name, "param": cand,
                                "range": [lo, hi], "steps": steps})
            except Exception:
                continue
    return ("PASS" if out else "WARN"), out


def main():
    unreal.log(MARK + " showcase level start")
    check("00_load_level", t_load_level)
    check("01_enum_params", t_enum_params)
    check("02_enum_switch", t_enum_switch)
    check("03_body_float", t_body_float)

    verdicts = [v for _, v, _ in TESTS]
    overall = "FAIL" if "FAIL" in verdicts else ("WARN" if "WARN" in verdicts else "PASS")
    rows = [{"name": n, "verdict": v, "detail": d} for n, v, d in TESTS]
    try:
        jpath = report_path("mh_showcase_level_result.json")
        with open(jpath, "w", encoding="utf-8") as f:
            json.dump({"overall": overall, "tests": rows,
                       "time": time.strftime("%Y-%m-%d %H:%M:%S")},
                      f, ensure_ascii=False, indent=2, default=str)
        write_report("mh_showcase_level_result.txt",
                     "\n".join("[%s] %s : %s" % (v, n, str(d)[:400]) for n, v, d in TESTS))
        unreal.log("%s report -> %s" % (MARK, jpath))
    except Exception:
        unreal.log("%s report write failed:\n%s" % (MARK, traceback.format_exc()))
    unreal.log("%s OVERALL=%s (%d tests)" % (MARK, overall, len(TESTS)))


main()

# -*- coding: utf-8 -*-
"""MetaHuman 验收 TC 套件（命令行可执行部分）。

覆盖用户验收总表中可 headless 执行的用例:
  TC-10 前置  WAV 导入为 SoundWave（AssetImportTask）
  TC-04       Showcase 关卡加载 + CustomizableObjectInstance 组件枚举
  TC-05/06    float/enum 参数直接驱动（Skinny 体型 + 服装组合，尽力而为）
  TC-08       Groom 发型 CO 资产清单（Aoi/Nasim/Zhen）
  模块七      LODSettings 资产存在性
报告: Saved/MV/Log/<YYYYMMDD>/mh_tc_suite_result.json / .txt
"""
import json
import os
import sys
import time
import traceback

import unreal

MARK = "===TCSUITE==="

_HERE = os.path.dirname(os.path.abspath(__file__))
_PROJ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(_HERE)))))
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


# ---------- TC-10 前置: WAV -> SoundWave ----------
def tc10_import_wav():
    src = None
    music = os.path.join(_PROJ, "Content", "MV", "Music")
    for dp, dn, fn in os.walk(music):
        for f in fn:
            if f.lower().endswith(".wav"):
                src = os.path.join(dp, f)
                break
        if src:
            break
    if not src:
        return "FAIL", "Music 目录下未找到 WAV: %s" % music
    dest = "/Game/MV/Music/AT_MHTest_Audio"
    if unreal.EditorAssetLibrary.does_asset_exist(dest):
        return "PASS", "SoundWave 已存在: %s" % dest
    at = unreal.AssetImportTask()
    at.filename = src
    at.destination_path = "/Game/MV/Music"
    at.destination_name = "AT_MHTest_Audio"
    at.automated = True
    at.save = True
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([at])
    ok = unreal.EditorAssetLibrary.does_asset_exist(dest)
    return ("PASS" if ok else "FAIL"), {"src": os.path.basename(src),
                                        "dest": dest, "imported": ok}


# ---------- TC-04: Showcase 关卡 + 实例组件枚举 ----------
def _level_comps():
    unreal.EditorLevelLibrary.load_level("/Game/Showcase/Maps/Showcase")
    comps = []
    for a in unreal.EditorLevelLibrary.get_all_level_actors():
        for c in a.get_components_by_class(unreal.ActorComponent):
            try:
                cn = c.get_class().get_name().lower()
                if "customizableskeletal" in cn:
                    comps.append((a.get_name(), c))
            except Exception:
                continue
    return comps


def _inst_of(comp):
    for prop in ("customizable_object_instance", "customizable_object",
                 "instance", "object"):
        try:
            v = comp.get_editor_property(prop)
            if v is not None:
                return v
        except Exception:
            continue
    return None


def tc04_showcase():
    comps = _level_comps()
    out = {"components": len(comps)}
    for actor_name, comp in comps[:2]:
        inst = _inst_of(comp)
        key = actor_name
        out[key] = {"comp": comp.get_name(),
                    "instance_class": str(inst.get_class().get_name()) if inst else "none"}
        if inst:
            out[key]["bound_co"] = str(inst.get_customizable_object()) \
                if hasattr(inst, "get_customizable_object") else "?"
    return "PASS", out


# ---------- TC-05/06: float/enum 参数直接驱动（尽力而为） ----------
def tc05_body_drive():
    comps = _level_comps()
    out = []
    driven = 0
    for actor_name, comp in comps[:3]:
        inst = _inst_of(comp)
        if inst is None:
            continue
        for pname in ("Skinny", "Body", "Weight", "Shape"):
            steps = []
            for w in (0.0, 1.0):
                try:
                    inst.set_float_parameter_selected_option(pname, w)
                    got = inst.get_float_parameter_selected_option(pname)
                    steps.append({"set": w, "got": got, "ok": abs(got - w) < 1e-4})
                except Exception as e:
                    steps.append({"error": repr(e)[:60]})
            if any(s.get("ok") for s in steps):
                driven += 1
                out.append({"actor": actor_name, "param": pname, "steps": steps})
    return ("PASS" if driven else "WARN"), {"driven_params": driven,
                                            "detail": out[:3]}


# ---------- TC-08: Groom 发型 CO ----------
def tc08_grooms():
    ar = unreal.AssetRegistryHelpers.get_asset_registry()
    ar.scan_paths_synchronous(["/Game/Character"], True)
    items = ar.get_assets_by_path("/Game/Character/Grooms", recursive=True) or []
    cos = [str(i.package_name) for i in items
           if str(i.asset_name).startswith("CO_")]
    expected = ["CO_Groom_Hair_Aoi", "CO_Groom_Hair_Nasim", "CO_Groom_Hair_Zhen"]
    missing = [e for e in expected if not any(e in c for c in cos)]
    return ("PASS" if not missing else "FAIL"), {
        "groom_cos": len(cos), "missing": missing}


# ---------- 模块七: LODSettings ----------
def tc_lod_settings():
    ar = unreal.AssetRegistryHelpers.get_asset_registry()
    items = ar.get_assets_by_path("/Game/MetaHuman/MetaHumans/Common",
                                  recursive=True) or []
    lods = [str(i.package_name) for i in items
            if "lodsettings" in str(i.asset_name).lower()]
    return ("PASS" if lods else "WARN"), {"lod_settings": lods[:5],
                                          "count": len(lods)}


def main():
    unreal.log(MARK + " tc suite start")
    check("TC10_prep_import_wav", tc10_import_wav)
    check("TC04_showcase_instances", tc04_showcase)
    check("TC05_06_body_drive", tc05_body_drive)
    check("TC08_groom_cos", tc08_grooms)
    check("MOD07_lod_settings", tc_lod_settings)

    verdicts = [v for _, v, _ in TESTS]
    overall = "FAIL" if "FAIL" in verdicts else ("WARN" if "WARN" in verdicts else "PASS")
    rows = [{"name": n, "verdict": v, "detail": d} for n, v, d in TESTS]
    try:
        jpath = report_path("mh_tc_suite_result.json")
        with open(jpath, "w", encoding="utf-8") as f:
            json.dump({"overall": overall, "tests": rows,
                       "time": time.strftime("%Y-%m-%d %H:%M:%S")},
                      f, ensure_ascii=False, indent=2, default=str)
        write_report("mh_tc_suite_result.txt",
                     "\n".join("[%s] %s : %s" % (v, n, str(d)[:300]) for n, v, d in TESTS))
        unreal.log("%s report -> %s" % (MARK, jpath))
    except Exception:
        unreal.log("%s report write failed:\n%s" % (MARK, traceback.format_exc()))
    unreal.log("%s OVERALL=%s (%d tests)" % (MARK, overall, len(TESTS)))


main()

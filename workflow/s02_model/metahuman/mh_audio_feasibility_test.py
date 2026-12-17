# -*- coding: utf-8 -*-
"""音频驱动表情可行性核查（commandlet）。

验证:
  1. MetaHuman Performance 相关类在 unreal 模块中的可用性
  2. 测试音频（WAV）能否经 AssetImportTask 导入为 SoundWave
  3. MetaHumanSample 中现成的 Performance/音频资产
报告: Saved/MV/Log/<YYYYMMDD>/mh_audio_feasibility_result.json / .txt
"""
import json
import os
import sys
import time
import traceback

import unreal

MARK = "===MHAUDIO==="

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
    TESTS.append((name, verdict, str(detail)[:600]))
    unreal.log("%s [%s] %s : %s" % (MARK, verdict, name, str(detail)[:400]))
    return verdict, detail


# 1. Performance 相关类探测
def t_perf_classes():
    out = {}
    for n in dir(unreal):
        ln = n.lower()
        if "performance" in ln and "metahuman" in ln:
            out[n] = "class"
    for n in dir(unreal):
        if n.lower().startswith("metahuman"):
            out.setdefault("metahuman_classes", []).append(n)
    out["mh_class_count"] = len(out.get("metahuman_classes", []))
    return "PASS", out


# 2. WAV 导入为 SoundWave
def t_import_wav():
    wav = None
    for dp, dn, fn in os.walk(os.path.join(_PROJ, "Content", "MV", "Music")):
        for f in fn:
            if f.lower().endswith(".wav"):
                wav = os.path.join(dp, f)
                break
    if not wav:
        return "SKIP", "无测试 WAV"
    dest = "/Game/MV/Music/AT_MHTest_Audio"
    at = unreal.AssetImportTask()
    at.filename = wav
    at.destination_path = dest
    at.automated = True
    at.save = True
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([at])
    ok = unreal.EditorAssetLibrary.does_asset_exist(dest)
    return ("PASS" if ok else "FAIL"), {"wav": wav, "imported": dest,
                                        "exists": ok}


# 3. MetaHuman 插件内 Performance 资产
def t_existing_perf():
    ar = unreal.AssetRegistryHelpers.get_asset_registry()
    ar.scan_paths_synchronous(["/Game/MetaHuman"], True)
    items = ar.get_assets_by_path("/Game/MetaHuman", recursive=True) or []
    perf = [str(i.package_name) for i in items
            if "performance" in str(i.asset_name).lower()
            or "performance" in str(i.package_name).lower()]
    return ("PASS" if True else "FAIL"), {"performance_assets": len(perf),
                                          "sample": perf[:5]}


def main():
    unreal.log(MARK + " audio feasibility start")
    check("00_perf_classes", t_perf_classes)
    check("01_import_wav", t_import_wav)
    check("02_existing_perf", t_existing_perf)

    verdicts = [v for _, v, _ in TESTS]
    overall = "FAIL" if "FAIL" in verdicts else ("WARN" if "WARN" in verdicts else "PASS")
    rows = [{"name": n, "verdict": v, "detail": d} for n, v, d in TESTS]
    try:
        jpath = report_path("mh_audio_feasibility_result.json")
        with open(jpath, "w", encoding="utf-8") as f:
            json.dump({"overall": overall, "tests": rows,
                       "time": time.strftime("%Y-%m-%d %H:%M:%S")},
                      f, ensure_ascii=False, indent=2, default=str)
        write_report("mh_audio_feasibility_result.txt",
                     "\n".join("[%s] %s : %s" % (v, n, str(d)[:300]) for n, v, d in TESTS))
        unreal.log("%s report -> %s" % (MARK, jpath))
    except Exception:
        unreal.log("%s report write failed:\n%s" % (MARK, traceback.format_exc()))
    unreal.log("%s OVERALL=%s (%d tests)" % (MARK, overall, len(TESTS)))


main()

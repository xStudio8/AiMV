# -*- coding: utf-8 -*-
"""零引用清单逐资产加载验证（commandlet）。

对零引用清单的每个资产执行 load_asset 并校验:
  - load 返回 None          -> LOAD-FAILED (损坏/不可加载)
  - 返回对象但类名异常      -> 记录实际类名
每 100 个写一次进度报告（断点可续）:
  Saved/MV/Log/20261119/mh_load_verify_progress.json
  Saved/MV/Log/20261119/mh_load_verify_result.json (最终)
"""
import json
import os
import sys
import time
import traceback

import unreal

_MARK = "===LOADVERIFY==="

_HERE = os.path.dirname(os.path.abspath(__file__))
_PROJ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.dirname(_HERE)))))
sys.path.insert(0, os.path.join(_PROJ, "Scripts", "MV"))

_LIST = os.path.join(_PROJ, "Saved", "MV", "Log", "20261119",
                     "mh_zero_ref_list.txt")
_PROGRESS = os.path.join(_PROJ, "Saved", "MV", "Log", "20261119",
                         "mh_load_verify_progress.json")
_FINAL = os.path.join(_PROJ, "Saved", "MV", "Log", "20261119",
                      "mh_load_verify_result.json")

items = []
with open(_LIST, encoding="utf-8") as f:
    for line in f:
        line = line.strip()
        if line and not line.startswith("#"):
            items.append(line)

# 断点续跑: 读取已有进度
done = []
if os.path.isfile(_PROGRESS):
    try:
        with open(_PROGRESS, encoding="utf-8") as f:
            prev = json.load(f)
        done = prev.get("done", [])
        unreal.log("%s resuming from offset %d" % (_MARK, len(done)))
    except Exception:
        done = []

BATCH = 100
failures = []
t0 = time.time()

for i in range(len(done), len(items)):
    pkg = items[i]
    entry = {"pkg": pkg}
    try:
        asset = unreal.load_asset(pkg)
        if asset is None:
            entry["verdict"] = "LOAD-FAILED"
            failures.append(entry)
        else:
            entry["verdict"] = "OK"
            entry["class"] = asset.get_class().get_name()
    except Exception as e:
        entry["verdict"] = "EXCEPTION"
        entry["error"] = repr(e)[:200]
        failures.append(entry)
    done.append(entry)

    if len(done) % BATCH == 0:
        with open(_PROGRESS, "w", encoding="utf-8") as f:
            json.dump({"done": done, "failures": failures,
                       "elapsed": round(time.time() - t0, 1)},
                      f, ensure_ascii=False, indent=1, default=str)
        unreal.log("%s progress %d/%d, failures=%d" % (
            _MARK, len(done), len(items), len(failures)))

report = {
    "total": len(items),
    "ok": sum(1 for e in done if e.get("verdict") == "OK"),
    "load_failed": sum(1 for e in done if e.get("verdict") == "LOAD-FAILED"),
    "exception": sum(1 for e in done if e.get("verdict") == "EXCEPTION"),
    "failures": failures,
    "time": time.strftime("%Y-%m-%d %H:%M:%S"),
}
with open(_FINAL, "w", encoding="utf-8") as f:
    json.dump(report, f, ensure_ascii=False, indent=1, default=str)
unreal.log("%s DONE ok=%d load_failed=%d exception=%d elapsed=%.0fs" % (
    MARK, report["ok"], report["load_failed"], report["exception"],
    time.time() - t0))

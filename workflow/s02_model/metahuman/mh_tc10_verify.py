# -*- coding: utf-8 -*-
"""TC-10 前置验证: AT_MHTest_Audio SoundWave 资产完整性检查。"""
import json
import os
import sys
import unreal

MARK = "===TC10VERIFY==="

_HERE = os.path.dirname(os.path.abspath(__file__))
_PROJ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.dirname(_HERE)))))
sys.path.insert(0, os.path.join(_PROJ, "Scripts", "MV"))
from mv_log import report_path, write_report  # noqa: E402

out = {}
asset = unreal.load_asset("/Game/MV/Music/AT_MHTest_Audio")
if asset is None:
    out["status"] = "FAIL: asset missing"
else:
    cls = asset.get_class().get_name()
    out["class"] = cls
    if cls == "SoundWave":
        try:
            out["duration"] = asset.get_duration()
            out["sample_rate"] = asset.get_sampling_rate()
        except AttributeError:
            out["duration"] = "api-not-exposed"
    out["status"] = "OK" if cls == "SoundWave" else "WRONG-CLASS"

unreal.log("%s %s" % (MARK, json.dumps(out, default=str, ensure_ascii=False)))
jpath = report_path("mh_tc10_verify_result.json")
with open(jpath, "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=2, default=str)
print(json.dumps(out, ensure_ascii=False, default=str))

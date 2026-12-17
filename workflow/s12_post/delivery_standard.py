"""交付标准实跑验证：6 个 MV 主工程逐项机判官方标准（写 mv-report/v1 envelope）。

消费方：blender_workflow.py --doctor 的 delivery_standard 检查项（只读报告，
新鲜度 + 字段重算），本脚本才是实跑者。判定项与阈值：
  fps=30 / fps_base=1.0、分辨率 3840x2160@100%、unit METRIC scale 1.0、
  view_transform=AgX、look=None、display sRGB、输出 PNG RGBA。

用法（Blender 内）：
  blender -b -noaudio --python Scripts/MV/workflow/s12_post/delivery_standard.py
"""
import json
import os
import sys
import time

import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))))  # <工程根>
sys.path.insert(0, os.path.join(ROOT, "Scripts", "MV"))
import mv_report  # noqa: E402

MV_DIR = os.path.join(ROOT, "MV", "pro")
OUT = os.path.join(ROOT, "MV", "workflow", "02_Rig", "_rigcheck",
                   "Delivery_Standard_Report.json")
MASTERS = ["mv_最初的声音_%s.blend" % n
           for n in ("SourMiku", "Nikki", "Naraka",
                     "HG_Abby", "SwordMaiden")]

# SPEC 单一事实源 = MV/workflow/_common.py（2026-11-13 起不再本地复制，
# 防止三处规格漂移；帧范围也在其中）
sys.path.insert(0, os.path.join(ROOT, "MV", "workflow"))
import _common as STEPS_COMMON  # noqa: E402

_SPEC = STEPS_COMMON.SPEC
REQUIRED = {
    "fps": tuple(_SPEC["fps"]),
    "res": tuple(_SPEC["res"]),
    "unit": tuple(_SPEC["unit"]),
    "view_transform": _SPEC["view_transform"],
    "look": _SPEC["look"],
    "display_device": _SPEC["display_device"],
    "file_format": _SPEC["file_format"],
    "color_mode": _SPEC["color_mode"],
}


def log(msg):
    print("[DELIV] %s" % msg, flush=True)


def check_master(fp):
    bpy.ops.wm.open_mainfile(filepath=fp)
    sc = bpy.context.scene
    r, vs = sc.render, sc.view_settings
    got = {
        "fps": (int(r.fps), float(r.fps_base)),
        "res": (int(r.resolution_x), int(r.resolution_y),
                int(r.resolution_percentage)),
        "unit": (sc.unit_settings.system,
                 float(sc.unit_settings.scale_length)),
        "view_transform": vs.view_transform,
        "look": vs.look,
        "display_device": sc.display_settings.display_device,
        "file_format": r.image_settings.file_format,
        "color_mode": r.image_settings.color_mode,
        "engine": r.engine,
    }
    bad = {k: {"expected": v, "got": got[k]}
           for k, v in REQUIRED.items() if got[k] != v}
    return {"file": fp, "engine": got["engine"],
            "bad_fields": bad, "verdict": "PASS" if not bad else "FAIL"}


def main():
    chars = {}
    for f in MASTERS:
        fp = os.path.join(MV_DIR, f)
        if not os.path.isfile(fp):
            chars[f] = {"file": fp, "verdict": "FAIL",
                        "bad_fields": {"file": {"expected": "存在", "got": "MISSING"}}}
            continue
        chars[f] = check_master(fp)
        log("%-32s %s bad=%s" % (f, chars[f]["verdict"],
                                 list(chars[f]["bad_fields"])))
    counts = {"PASS": sum(1 for c in chars.values() if c["verdict"] == "PASS"),
              "FAIL": sum(1 for c in chars.values() if c["verdict"] == "FAIL")}
    verdict = "PASS" if counts["FAIL"] == 0 else "FAIL"
    mv_report.write_report(
        OUT, {"masters": chars, "required": {k: list(v) if isinstance(v, tuple) else v
                                             for k, v in REQUIRED.items()}},
        generator="DELIVERY_STANDARD", verdict=verdict, counts=counts,
        run_complete=True, full_coverage=True,
        sources=[os.path.join(MV_DIR, f) for f in MASTERS])
    log("REPORT=%s verdict=%s counts=%s" % (OUT, verdict, counts))


main()

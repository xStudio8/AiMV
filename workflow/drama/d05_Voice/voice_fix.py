# -*- coding: utf-8 -*-
"""04 voice 修复：从 d05_Voice_lipsync 任务 JSON 自动铺对白 SOUND strip。

任务来源（plan_link/produce 产物）：<工程根>/Assets/mv/pro/drama_tasks/
  - d05_Voice_lipsync.json（首选，含 wav + 帧区间）
任一 wav 缺失 → FAIL 且不保存 master（不落半成品，对齐 FR-008）；
全部就位 → 逐镜铺 SOUND strip（VOX-<shot_id>）+ 内存内复测覆盖率。

用法:
  blender -b Assets/mv/pro/drama_master.blend -noaudio --python d05_Voice/voice_fix.py
"""
import json
import os
import sys

_HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import bpy  # noqa: E402

import common  # noqa: E402

_TASK_SCHEMA = "drama-stage-task/v1"


def load_task():
    root = common.repo_root()
    path = os.path.join(root, "Assets", "mv", "pro", "drama_tasks",
                        "d05_Voice_lipsync.json") if root else ""
    if not path or not os.path.isfile(path):
        return None
    with open(path, "r", encoding="utf-8") as fh:
        task = json.load(fh)
    return task if task.get("schema") == _TASK_SCHEMA else None


def main():
    levels = []
    task = load_task()
    if task is None:
        levels.append(("voice_fix", "FAIL",
                       "缺 d05_Voice_lipsync.json（先跑 produce + lipsync 清单）"))
        common.finish("04_voice", levels, {"mode": "fix"}, suffix="fix")

    sc = bpy.context.scene
    se = sc.sequence_editor_create()
    missing, laid = [], []
    for shot in task.get("shots", []):
        wav = shot.get("wav") or ""
        root = common.repo_root()
        wav_path = os.path.join(root, wav) if root and not os.path.isabs(wav) else wav
        if not wav or not os.path.isfile(wav_path):
            missing.append(shot.get("shot_id", "?"))
            continue
        s, e = int(shot["start_frame"]), int(shot["end_frame"])
        # 5.2+ 实测（参考项目 music_fix）：new_sound 逐参必填
        # （name, filepath, channel, frame_start），strip 区间为开区间
        strip = se.strips.new_sound("VOX-%s" % shot["shot_id"],
                                    wav_path, 1, s)
        strip.frame_final_end = e + 1
        laid.append(strip.name)
    if missing:
        levels.append(("voice_fix", "FAIL",
                       "缺 wav 不落盘: %s" % ", ".join(missing[:5])))
        common.finish("04_voice", levels, {"mode": "fix"}, suffix="fix")

    levels.append(("voice_fix", "PASS", "已铺 %d 条对白 strip" % len(laid)))
    if laid:
        bpy.ops.wm.save_mainfile()
    cov, spans = common.strip_union_coverage(sc)
    level = common.coverage_level(cov) if cov is not None else "WARN"
    levels.append(("voice_recheck", level,
                   "对白并集覆盖率 %.1f%% (%d 段)" % ((cov or 0) * 100, len(spans))))
    common.finish("04_voice", levels, {"mode": "fix"}, suffix="fix")


if __name__ == "__main__":
    main()

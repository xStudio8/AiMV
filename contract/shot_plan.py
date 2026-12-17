# -*- coding: utf-8 -*-
"""MV 镜头事件计划：节拍/能量驱动的唯一规划实现（纯 Python）。

模块功能：把 sections.json 的段落、energy/light、角色机位池和可选节拍网格
翻译成确定性的镜头列表；供 UE 装配计划与旧 s09 管线共用。不 import unreal/bpy。
"""
import argparse
import json
import math
import sys

from contract.sections import load as load_sections, to_frames, validate as validate_sections
from contract.sections import split_shots

CAMERA_ACTORS = ("MV_Cam_Wide", "MV_Cam_Close", "MV_Cam_Side", "MV_Cam_High")
SHOT_PLAN = {"warm": 4, "neutral": 8, "cold": 0}
# (energy_upper_bound, beats_per_shot); sections.json energy 契约是 1-5。
ENERGY_SHOT_BEATS = ((2, 8), (3, 4), (5, 2))
ROLE_CAM_POOL = {
    "intro":      ("MV_Cam_Wide", "MV_Cam_High"),
    "verse":      ("MV_Cam_Wide", "MV_Cam_Close", "MV_Cam_Side"),
    "prechorus":  ("MV_Cam_Close", "MV_Cam_Side", "MV_Cam_Wide"),
    "chorus":     ("MV_Cam_Close", "MV_Cam_Side", "MV_Cam_Close", "MV_Cam_Wide"),
    "postchorus": ("MV_Cam_Close", "MV_Cam_Wide"),
    "bridge":     ("MV_Cam_High",),
    "interlude":  ("MV_Cam_Side", "MV_Cam_Wide"),
    "outro":      ("MV_Cam_Close", "MV_Cam_Wide"),
}


def beats_for_energy(energy):
    """energy 1-5 -> 每镜头节拍数；缺失返回 None，非法值防御性返回 8。"""
    if energy is None:
        return None
    if isinstance(energy, bool) or not isinstance(energy, (int, float)):
        return 8
    try:
        value = float(energy)
    except (TypeError, ValueError):
        return 8
    if not math.isfinite(value) or value < 1 or value > 5:
        return 8
    for upper, beats in ENERGY_SHOT_BEATS:
        if value <= upper:
            return beats
    return 8


def role(sec):
    """段落 id/label -> 角色池键；空/未知回退 verse。"""
    for key in ("id", "label"):
        text = str((sec or {}).get(key) or "").strip().lower()
        if not text:
            continue
        prefix = ""
        for ch in text:
            if not ("a" <= ch <= "z"):
                break
            prefix += ch
        if prefix in ROLE_CAM_POOL:
            return prefix
    return "verse"


def _light_beats(sec):
    light = ""
    if isinstance(sec, dict) and isinstance(sec.get("light"), str):
        light = sec["light"]
    return SHOT_PLAN.get(light, SHOT_PLAN["neutral"])


def _beats_per_shot(sec):
    energy = sec.get("energy") if isinstance(sec, dict) else None
    if energy is None:
        return _light_beats(sec)
    value = beats_for_energy(energy)
    return SHOT_PLAN["neutral"] if value is None else value


def _section_start(sec, fps):
    try:
        return int(round(float((sec or {}).get("start") or 0) * float(fps)))
    except (TypeError, ValueError):
        return 0


def plan_section_shots(sec, length, fps, bpm, beats=None):
    """计算一个 section 的多镜头切分，返回 [(f0, f1, cam)] 本地帧 + 完整机位名。"""
    sec = sec or {}
    try:
        fps = float(fps)
    except (TypeError, ValueError):
        fps = 30.0
    try:
        bpm = float(bpm) if bpm else 0.0
    except (TypeError, ValueError):
        bpm = 0.0
    try:
        length = float(length)
    except (TypeError, ValueError):
        length = 0.0

    beats_per_shot = _beats_per_shot(sec)
    beat = fps * 60.0 / bpm if bpm > 0 else 0.0
    shots = split_shots(length, beats_per_shot, beat, beats=beats,
                        sec_start=_section_start(sec, fps))
    if not shots:
        return []

    pool = ROLE_CAM_POOL.get(role(sec), CAMERA_ACTORS)
    anchor = sec.get("cam")
    if anchor not in pool:
        anchor = pool[0]
    if beats_per_shot <= 0 or beat <= 0:
        return [(f0, f1, anchor) for f0, f1 in shots]

    out = []
    for i, (f0, f1) in enumerate(shots):
        cam = anchor if i == 0 else pool[i % len(pool)]
        out.append((f0, f1, cam))
    return out


def plan_song_shots(sections, frame_end=None):
    """整首歌 -> 绝对帧镜头列表；frame_end 裁切，末镜强制落在 frame_end。"""
    fps = int(sections["fps"])
    frames = to_frames(sections)
    by_id = {s.get("id"): s for s in sections.get("sections") or []
             if isinstance(s, dict)}
    beats_info = sections.get("beats") or {}
    beats = beats_info.get("beats") if isinstance(beats_info, dict) else None
    bpm = sections.get("bpm")
    limit = int(frame_end) if frame_end is not None else None

    cuts = []
    for sid, st, en in frames:
        sec = by_id.get(sid) or {"id": sid, "start": st / float(fps), "end": en / float(fps)}
        length = int(en) - int(st)
        if length <= 0:
            continue
        for f0, f1, cam in plan_section_shots(sec, length, fps, bpm, beats=beats):
            start = int(st) + int(round(f0))
            end = int(st) + int(round(f1))
            if limit is not None:
                start = min(start, limit)
                end = min(end, limit)
            if end <= start:
                continue
            cuts.append({
                "section_id": sid,
                "start_frame": start,
                "end_frame": end,
                "camera": cam,
            })

    if limit is not None and cuts and cuts[-1]["end_frame"] != limit:
        cuts[-1]["end_frame"] = limit
    return cuts


def validate_plan(cuts, frame_start, frame_end):
    """返回可读错误列表；空=计划覆盖完整且机位合法。"""
    errs = []
    if not isinstance(cuts, list) or not cuts:
        return ["shot plan is empty"]
    try:
        frame_start = int(frame_start)
        frame_end = int(frame_end)
    except (TypeError, ValueError):
        return ["frame_start/frame_end must be integers"]
    if cuts[0].get("start_frame") != frame_start:
        errs.append("first shot starts at %r, expected %d"
                    % (cuts[0].get("start_frame"), frame_start))
    if cuts[-1].get("end_frame") != frame_end:
        errs.append("last shot ends at %r, expected %d"
                    % (cuts[-1].get("end_frame"), frame_end))
    prev_end = None
    for i, cut in enumerate(cuts):
        start = cut.get("start_frame")
        end = cut.get("end_frame")
        if not isinstance(start, int) or not isinstance(end, int):
            errs.append("shot[%d] frames must be integers" % i)
            continue
        if end <= start:
            errs.append("shot[%d] end_frame %d <= start_frame %d" % (i, end, start))
        if prev_end is not None and start != prev_end:
            kind = "gap" if start > prev_end else "overlap"
            errs.append("shot[%d] %s: start %d != previous end %d"
                        % (i, kind, start, prev_end))
        prev_end = end
        if cut.get("camera") not in CAMERA_ACTORS:
            errs.append("shot[%d] unknown camera %r" % (i, cut.get("camera")))
    return errs


def _cli(argv=None):
    ap = argparse.ArgumentParser(description="MV shot plan checker")
    ap.add_argument("--check", dest="path", required=True, help="sections.json path")
    ap.add_argument("--frame-end", type=int, default=None,
                    help="optional absolute end frame (default: last section end)")
    ap.add_argument("--json", action="store_true", help="print the full plan as JSON")
    args = ap.parse_args(argv)

    try:
        data = load_sections(args.path)
    except Exception as e:
        print("LOAD FAILED: %s" % e, file=sys.stderr)
        return 1
    errs = validate_sections(data)
    if errs:
        print("VALIDATION FAILED:", file=sys.stderr)
        for err in errs:
            print("  - " + err, file=sys.stderr)
        return 1

    frames = to_frames(data)
    frame_end = args.frame_end if args.frame_end is not None else (
        frames[-1][2] if frames else 0)
    cuts = plan_song_shots(data, frame_end=frame_end)
    plan_errs = validate_plan(cuts, 0, frame_end)
    print("sections=%d shots=%d first=%s last=%s coverage=%s" % (
        len(data["sections"]), len(cuts),
        cuts[0]["start_frame"] if cuts else "-",
        cuts[-1]["end_frame"] if cuts else "-",
        "ok" if not plan_errs else "FAIL"))
    if plan_errs:
        for err in plan_errs:
            print("  - " + err, file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(cuts, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli())

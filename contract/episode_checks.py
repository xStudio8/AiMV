# -*- coding: utf-8 -*-
"""episode_checks.py — episode.schema 契约校验（唯一事实源）。

补建说明（封神演义×AiMV 验证发现）：
  上游 shuohao_adapter.py / front_chain.py 均 `from contract.episode_checks
  import validate_episode`，但本文件在仓库检出中缺失，导致干净仓库拉下来
  适配层 import 即崩。本实现按 adapter.build_episode 产出结构与
  episode.schema.json 口径补齐，规则只在此处，qa/解释器/单测只消费。

校验口径：
  validate_episode(ep) -> (errors, warnings)
    errors   非空即编译失败（阻断）
    warnings 非空仅告警（不阻断）

episode 形状（adapter 产出）：
  {
    "episode_id": str,           # 非空、schema 合法（^[A-Za-z][A-Za-z0-9_-]*$）
    "fps": int>0,
    "resolution": [w, h],        # 可选，给出则须为 2 正整数
    "map": str,                  # 可选
    "shots": [ shot, ... ]       # 至少 1 个
  }
  shot = {
    "shot_id": str,              # 集内唯一、非空
    "label": str,
    "camera": {"loc":[x,y,z], "rot":[rx,ry,rz], "fov":num, "movement": enum},
    "cut_start": int>=0,         # 帧
    "cut_end":   int>cut_start,  # 帧，严格递增（连续时间轴）
    "set": {"asset": str},       # 可选
    "characters": [str],         # 可选
    "dialogue_ref": [...],       # 可选
  }
"""
from __future__ import annotations

import re

# ---- movement 枚举（与 shuohao_adapter.MOVEMENT_MAP 值域一致）----
MOVEMENT_ENUM = {
    "static", "dolly_in", "dolly_out", "zoom_in", "zoom_out",
    "pan_left", "pan_right", "truck_left", "truck_right",
    "tilt_up", "tilt_down", "pedestal_up", "pedestal_down",
    "arc", "tracking", "pov", "handheld",
}

_EP_ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_-]*$")


def _is_num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _is_int(x):
    return isinstance(x, int) and not isinstance(x, bool)


def _check_camera(cam, path, errors, warnings):
    if not isinstance(cam, dict):
        errors.append("%s: camera 须为对象" % path)
        return
    for k in ("loc", "rot"):
        v = cam.get(k)
        if not (isinstance(v, list) and len(v) == 3 and all(_is_num(i) for i in v)):
            errors.append("%s.camera.%s 须为 3 元数值数组" % (path, k))
    fov = cam.get("fov")
    if not _is_num(fov):
        errors.append("%s.camera.fov 须为数值" % path)
    mov = cam.get("movement")
    if mov not in MOVEMENT_ENUM:
        errors.append("%s.camera.movement=%r 不在枚举内" % (path, mov))


def _check_shot(shot, idx, seen_ids, errors, warnings):
    path = "shots[%d]" % idx
    if not isinstance(shot, dict):
        errors.append("%s 须为对象" % path)
        return
    sid = shot.get("shot_id")
    if not isinstance(sid, str) or not sid.strip():
        errors.append("%s.shot_id 缺失或为空" % path)
    else:
        if sid in seen_ids:
            errors.append("%s.shot_id=%s 重复" % (path, sid))
        seen_ids.add(sid)
    if not isinstance(shot.get("label"), str):
        warnings.append("%s.label 建议为字符串" % path)
    _check_camera(shot.get("camera"), path, errors, warnings)
    cs, ce = shot.get("cut_start"), shot.get("cut_end")
    if not _is_int(cs) or cs < 0:
        errors.append("%s.cut_start 须为 >=0 整数帧" % path)
    if not _is_int(ce) or ce <= (cs if _is_int(cs) else -1):
        errors.append("%s.cut_end(%r) 须为 > cut_start(%r) 的整数帧" % (path, ce, cs))
    st = shot.get("set")
    if st is not None and not (isinstance(st, dict) and isinstance(st.get("asset"), str)):
        warnings.append("%s.set 建议为 {asset: str}" % path)


def validate_episode(ep):
    """episode dict -> (errors, warnings)。errors 非空即 FAIL。"""
    errors, warnings = [], []
    if not isinstance(ep, dict):
        return ["episode 须为对象"], []

    eid = ep.get("episode_id")
    if not isinstance(eid, str) or not _EP_ID_RE.match(eid):
        errors.append("episode_id=%r 非法（须 ^[A-Za-z][A-Za-z0-9_-]*$）" % eid)

    fps = ep.get("fps")
    if not _is_int(fps) or fps <= 0:
        errors.append("fps=%r 须为正整数" % fps)

    res = ep.get("resolution")
    if res is not None:
        if not (isinstance(res, list) and len(res) == 2
                and all(_is_int(i) and i > 0 for i in res)):
            errors.append("resolution 须为 [w>0, h>0]")

    shots = ep.get("shots")
    if not isinstance(shots, list) or len(shots) == 0:
        errors.append("shots 须为非空数组")
        return errors, warnings

    seen_ids = set()
    prev_end = 0
    for i, sh in enumerate(shots):
        _check_shot(sh, i, seen_ids, errors, warnings)
        # 连续时间轴：后一镜 cut_start 应接前一镜 cut_end（告警级，允许留白）
        if isinstance(sh, dict):
            cs = sh.get("cut_start")
            if _is_int(cs) and _is_int(prev_end) and cs < prev_end:
                warnings.append("shots[%d].cut_start=%d 早于上一镜 cut_end=%d（时间轴回退）"
                                % (i, cs, prev_end))
            if _is_int(sh.get("cut_end")):
                prev_end = sh["cut_end"]
    return errors, warnings


def summarize(ep):
    """给报告的体检摘要。"""
    errors, warnings = validate_episode(ep)
    shots = ep.get("shots") or []
    rigs = set()
    for s in shots:
        c = (s or {}).get("camera") or {}
        rigs.add((tuple(c.get("loc") or []), tuple(c.get("rot") or []), c.get("fov")))
    return {
        "episode_id": ep.get("episode_id"),
        "shots": len(shots),
        "errors": len(errors),
        "warnings": len(warnings),
        "distinct_rig": len(rigs),
        "shots_with_characters": sum(1 for s in shots if (s or {}).get("characters")),
        "shots_with_dialogue": sum(1 for s in shots if (s or {}).get("dialogue_ref")),
    }


if __name__ == "__main__":
    import json
    import sys
    if len(sys.argv) < 2:
        print("usage: python -m contract.episode_checks <episode.json>")
        raise SystemExit(2)
    with open(sys.argv[1], encoding="utf-8") as f:
        data = json.load(f)
    errs, warns = validate_episode(data)
    print("VERDICT=%s errors=%d warnings=%d"
          % ("PASS" if not errs else "FAIL", len(errs), len(warns)))
    for e in errs[:20]:
        print("  ERR :", e)
    for w in warns[:10]:
        print("  WARN:", w)
    raise SystemExit(0 if not errs else 1)

# -*- coding: utf-8 -*-
"""小说/剧本分镜 JSON → drama_sections.json（story-shot-agent / drama-skills 适配层）。

模块功能：把上游开源分镜工具的输出归一成主干 `contract/drama_sections` 契约。
上游（story-shot-agent、drama-skills 等）单独运行，本脚本只读它落盘的 JSON；
字段做兼容映射，缺省/重复 shot_id 统一重编号，写盘前强制跑契约校验。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_MV = os.path.dirname(os.path.dirname(os.path.dirname(_HERE)))
if _MV not in sys.path:
    sys.path.insert(0, _MV)

from contract.drama_sections import (  # noqa: E402
    DramaError, DramaScript, Shot, XIANXIA_ARCHETYPE, XIANXIA_LOCATIONS,
)


def _text(value, default=""):
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, list):
        return " ".join(str(item).strip() for item in value if str(item).strip())
    if value is None:
        return default
    return str(value).strip()


def _number(value, default):
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    match = re.search(r"[-+]?\d+(?:\.\d+)?", _text(value))
    return float(match.group(0)) if match else float(default)


def _names(value):
    if isinstance(value, str):
        parts = [part.strip() for part in value.replace("，", ",").split(",")]
    elif isinstance(value, list):
        parts = [_text(item) for item in value]
    else:
        parts = []
    return [part for part in parts if part]


def _camera(value):
    if isinstance(value, dict):
        return value
    move = _text(value, "fixed") or "fixed"
    return {"lens_mm": 35, "move": move}


def _shot(raw, index, fallback_prefix="SH"):
    if not isinstance(raw, dict):
        raise DramaError("分镜条目必须是对象: shots[%d]" % index)
    shot_id = _text(raw.get("shot_id") or raw.get("id"))
    if not shot_id:
        shot_id = "%s%03d" % (fallback_prefix, index + 1)
    return Shot(
        shot_id=shot_id,
        location=_text(raw.get("location") or raw.get("scene")
                       or raw.get("place")),
        time_of_day=_text(raw.get("time_of_day") or raw.get("time"), "日") or "日",
        mood=_text(raw.get("mood") or raw.get("emotion")),
        characters=_names(raw.get("characters") or raw.get("chars")
                          or raw.get("roles")),
        dialogue=_text(raw.get("dialogue") or raw.get("line")
                       or raw.get("subtitle")),
        camera=_camera(raw.get("camera")),
        duration_sec=_number(
            raw["duration_sec"] if "duration_sec" in raw else
            raw["dur_sec"] if "dur_sec" in raw else raw.get("duration"), 3.0),
        vfx_hint=_text(raw.get("vfx_hint") or raw.get("vfx")),
    )


def _unique(shots):
    """显式/生成 ID 都可能重复；按首次出现保留，重复项改用确定性后缀。"""
    used = set()
    result = []
    for index, shot in enumerate(shots):
        base = shot.shot_id or "SH%03d" % (index + 1)
        candidate = base
        suffix = 2
        while candidate in used:
            candidate = "%s_%02d" % (base, suffix)
            suffix += 1
        used.add(candidate)
        if candidate != shot.shot_id:
            shot = Shot(**{**shot.__dict__, "shot_id": candidate})
        result.append(shot)
    return result


def _flatten(raw):
    """支持 {shots:[...]} 与 {scenes:[{shots:[...]}]} 两种上游形态。"""
    if isinstance(raw, list):
        return raw
    if not isinstance(raw, dict):
        raise DramaError("上游 JSON 根节点必须是对象或数组")
    if isinstance(raw.get("shots"), list):
        return raw["shots"]
    scenes = raw.get("scenes")
    if isinstance(scenes, list):
        shots = []
        for scene_index, scene in enumerate(scenes, 1):
            if not isinstance(scene, dict):
                raise DramaError("scenes[%d] 必须是对象" % (scene_index - 1))
            raw_shots = scene.get("shots") or []
            if not isinstance(raw_shots, list):
                raise DramaError("scenes[%d].shots 必须是数组" % (scene_index - 1))
            for shot_index, shot in enumerate(raw_shots):
                if not isinstance(shot, dict):
                    raise DramaError("scenes[%d].shots[%d] 必须是对象"
                                     % (scene_index - 1, shot_index))
                merged = dict(shot)
                if not _text(merged.get("location")):
                    merged["location"] = scene.get("location") or scene.get("scene", "")
                merged.setdefault("id", "SC%03d_C%02d" % (
                    scene_index, len(shots) + 1))
                shots.append(merged)
        return shots
    raise DramaError("上游 JSON 缺少 shots 或 scenes 数组")


def from_story_shot_agent(agent_json, fps=24):
    shots = [_shot(raw, index) for index, raw in enumerate(_flatten(agent_json))]
    script = DramaScript(
        title=_text(agent_json.get("title"), "untitled") if isinstance(agent_json, dict)
        else "untitled",
        fps=int(fps), shots=_unique(shots))
    errors = script.validate()
    if errors:
        raise DramaError("; ".join(errors))
    return script


def from_drama_skills(cards, title="untitled", fps=24):
    if isinstance(cards, dict):
        cards = _flatten(cards)
    if not isinstance(cards, list):
        raise DramaError("drama-skills 输出必须是分镜卡数组或 {shots:[...]}")
    shots = [_shot(card, index, fallback_prefix="SC001_C")
             for index, card in enumerate(cards)]
    script = DramaScript(title=_text(title, "untitled"), fps=int(fps),
                         shots=_unique(shots))
    errors = script.validate()
    if errors:
        raise DramaError("; ".join(errors))
    return script


def load(path, fps=24, title="untitled"):
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    if isinstance(data, dict) and (isinstance(data.get("shots"), list)
                                   or isinstance(data.get("scenes"), list)):
        return from_story_shot_agent(data, fps=fps)
    return from_drama_skills(data, title=title, fps=fps)


SYSTEM_HINT = ("你是仙侠短剧分镜助手。地点仅限: " + "/".join(XIANXIA_LOCATIONS) +
               "; 角色原型仅限: " + "/".join(XIANXIA_ARCHETYPE) +
               "。输出 JSON: {title, shots:[{id,location,time_of_day,mood,"
               "chars[],dialogue,camera:{lens_mm,move},dur_sec,vfx_hint}]}")


def main():
    parser = argparse.ArgumentParser(description="上游分镜 JSON → drama_sections")
    parser.add_argument("--in", dest="inp", required=True)
    parser.add_argument("--out", dest="out", default="drama_sections.json")
    parser.add_argument("--fps", type=int, default=24)
    parser.add_argument("--title", default="untitled")
    args = parser.parse_args()
    try:
        script = load(args.inp, fps=args.fps, title=args.title)
    except (DramaError, ValueError, OSError) as exc:
        raise SystemExit(str(exc))
    script.dump(args.out)
    print("[ok] %s shots=%d frames=%d" % (args.out, len(script.shots),
                                          script.total_frames()))
    print("[hint] LLM few-shot system:", SYSTEM_HINT[:80], "...")


if __name__ == "__main__":
    sys.exit(main())

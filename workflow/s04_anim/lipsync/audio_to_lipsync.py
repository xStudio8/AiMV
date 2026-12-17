# -*- coding: utf-8 -*-
"""音频 → 口型/面部动画任务清单（MetaHuman / NeuroSync / Audio2Face）。

模块功能：把短剧分场里的台词 wav 组织成逐镜任务 `lipsync-manifest/v1`，
带镜头帧区间、角色与目标 AnimSequence 路径；真正的烘焙由 UE（MetaHuman
Animator）或对应开源播放器/Live Link 链执行。本模块不假装能替代这些后端。
"""
from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys

_MV = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))
if _MV not in sys.path:
    sys.path.insert(0, _MV)

from contract.drama_sections import safe_shot_name  # noqa: E402

MANIFEST_SCHEMA = "lipsync-manifest/v1"
BACKENDS = ("metahuman", "neurosync", "a2f")


def _atomic_json(path, data):
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def build_manifest(drama_sections, wav_dir, out_path=None, backend="metahuman",
                   fps=None, require_wav=True):
    """返回 manifest；out_path 非空时原子落盘。wav 缺失默认显式失败。"""
    if not isinstance(drama_sections, dict):
        raise ValueError("drama sections 根节点必须是对象")
    shots = drama_sections.get("shots")
    if not isinstance(shots, list):
        raise ValueError("drama sections 缺少 shots 数组")
    if backend not in BACKENDS:
        raise ValueError("未知 lipsync 后端: %s（可选 %s）"
                         % (backend, "/".join(BACKENDS)))
    source_fps = 30 if fps is None else fps
    try:
        numeric_fps = float(source_fps)
    except (TypeError, ValueError):
        raise ValueError("fps 必须是正整数")
    if numeric_fps <= 0 or not numeric_fps.is_integer():
        raise ValueError("fps 必须是正整数")
    source_fps = int(numeric_fps)

    jobs = []
    errors = []
    cursor_frame = 0
    for index, shot in enumerate(shots):
        tag = "shots[%d]" % index
        if not isinstance(shot, dict) or not shot.get("shot_id"):
            errors.append("%s 缺少 shot_id" % tag)
            continue
        duration = shot.get("duration_sec", 3.0)
        try:
            duration = float(duration)
        except (TypeError, ValueError):
            errors.append("%s.duration_sec 不是数字" % tag)
            continue
        if not math.isfinite(duration) or duration <= 0:
            errors.append("%s.duration_sec 必须为正" % tag)
            continue
        frames = int(round(duration * source_fps))
        if frames < 1:
            errors.append("%s.duration_sec 至少 1 帧" % tag)
            continue
        start_frame = cursor_frame
        end_frame = start_frame + frames
        cursor_frame = end_frame
        dialogue = shot.get("dialogue") or ""
        if not isinstance(dialogue, str):
            errors.append("%s.dialogue 必须是字符串" % tag)
            continue
        if dialogue.strip():
            characters = shot.get("characters") or []
            if not isinstance(characters, list):
                errors.append("%s.characters 必须是字符串数组" % tag)
                continue
            character = next((name for name in characters
                              if isinstance(name, str) and name.strip()), "")
            if not character:
                errors.append("%s 有台词但没有 characters[0]" % tag)
                continue
            shot_name = safe_shot_name(shot["shot_id"])
            wav = os.path.join(wav_dir, "%s.wav" % shot_name)
            missing = not os.path.isfile(wav)
            if missing and require_wav:
                errors.append("缺少 wav: %s" % wav)
            jobs.append({
                "shot_id": shot["shot_id"],
                "wav": os.path.abspath(wav),
                "wav_missing": missing,
                "character": character,
                "out_anim": "/Game/Drama/Anim/Lipsync/LS_%s" % shot_name,
                "start_frame": start_frame,
                "end_frame": end_frame,
                "duration_sec": duration,
                "fps": source_fps,
            })

    if errors:
        raise ValueError("; ".join(errors))
    manifest = {
        "schema": MANIFEST_SCHEMA,
        "backend": backend,
        "fps": source_fps,
        "source": drama_sections.get("title", ""),
        "jobs": jobs,
    }
    if out_path:
        _atomic_json(out_path, manifest)
    return manifest


def run_neurosync(manifest, player_exe):
    """逐任务顺序触发 NeuroSync Player；失败即停，不留下孤儿进程。"""
    if not os.path.isfile(player_exe):
        raise FileNotFoundError("NeuroSync Player 不存在: %s" % player_exe)
    for job in manifest.get("jobs", []):
        if job.get("wav_missing"):
            raise FileNotFoundError("任务缺少 wav: %s" % job.get("wav"))
        print("[lipsync] neurosync %s -> %s"
              % (job["shot_id"], job["character"]))
        subprocess.run([player_exe, "--wav", job["wav"],
                        "--subject", job["character"]], check=True)


def main():
    parser = argparse.ArgumentParser(description="短剧口型任务清单")
    parser.add_argument("--sections", required=True)
    parser.add_argument("--wav-dir", default="Saved/Drama/Audio")
    parser.add_argument("--out", default="lipsync_manifest.json")
    parser.add_argument("--backend", default="metahuman", choices=BACKENDS)
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--allow-missing-wav", action="store_true")
    parser.add_argument("--player-exe", default="")
    parser.add_argument("--run-player", action="store_true")
    args = parser.parse_args()

    with open(args.sections, encoding="utf-8") as handle:
        sections = json.load(handle)
    try:
        manifest = build_manifest(
            sections, args.wav_dir, args.out, backend=args.backend,
            fps=args.fps, require_wav=not args.allow_missing_wav)
    except ValueError as exc:
        raise SystemExit(str(exc))
    print("[ok] lipsync backend=%s jobs=%d -> %s"
          % (args.backend, len(manifest["jobs"]), args.out))
    if args.run_player:
        if args.backend != "neurosync":
            raise SystemExit("--run-player 只适用于 --backend neurosync")
        if not args.player_exe:
            raise SystemExit("--run-player 需要 --player-exe")
        run_neurosync(manifest, args.player_exe)
    else:
        print("[next] MetaHuman 走引擎内 Animator；neurosync/a2f 走 Live Link 后 bake")


if __name__ == "__main__":
    sys.exit(main())

# -*- coding: utf-8 -*-
"""短剧计划生成器（不再伪造主干 handoff v1）。

模块功能：把 `drama_sections.json` + `shot_assets.json` 合并成逐镜计划
`drama_plan.json`，并生成主干唯一入口可消费的 `sections.json`；
`assemble` 只校验用户提供的真实 handoff v1，再打印/执行主干命令。

边界：真正的 Blender→UE handoff 必须由模型导出器产出；本模块不写
mesh_asset / anim_fbx 等字段，避免生成 handoff_verify 必 FAIL 的假清单。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import subprocess
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_MV = os.path.dirname(os.path.dirname(_HERE))
if _MV not in sys.path:
    sys.path.insert(0, _MV)

from contract.drama_sections import DramaScript  # noqa: E402
from contract.handoff import ManifestError, load_manifest  # noqa: E402
from contract.paths import PROJECT, UE_CMD, UPROJECT  # noqa: E402
from contract.sections import load as load_sections  # noqa: E402
from contract.sections import validate as validate_sections  # noqa: E402

PLAN_SCHEMA = "drama-plan/v1"
PIPELINE_FPS = 30


def _fingerprint(obj):
    return hashlib.sha256(
        json.dumps(obj, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()


def _write_json(path, data):
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def _load_bindings(path):
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("shot_assets 根节点必须是对象: %s" % path)
    bindings = data.get("shots", data)
    if not isinstance(bindings, dict):
        raise ValueError("shot_assets.shots 必须是 {shot_id: binding} 对象: %s" % path)
    return bindings


def _binding_problem(binding):
    if not isinstance(binding, dict):
        return "binding 不是对象"
    scene = binding.get("scene")
    characters = binding.get("characters")
    if characters is None:
        characters = []
    if not isinstance(characters, list):
        return "characters 必须是数组"
    if not (isinstance(scene, dict) and scene.get("asset_id")) and not characters:
        return "既没有 scene.asset_id 也没有 characters"
    return ""


def make_plan(shot_assets_path, sections_path, episode, out_dir,
              audio_path=None, fps: float = PIPELINE_FPS):
    """生成 drama_plan.json；有 audio 时再生成主干 sections.json。"""
    try:
        fps_value = float(fps)
    except (TypeError, ValueError):
        raise ValueError("主干 sections 只接受 fps=%d（当前 %s）"
                         % (PIPELINE_FPS, fps))
    if not math.isfinite(fps_value) or fps_value != PIPELINE_FPS:
        raise ValueError("主干 sections 只接受 fps=%d（当前 %s）"
                         % (PIPELINE_FPS, fps))
    script = DramaScript.load(sections_path)
    bindings = _load_bindings(shot_assets_path)

    shots = []
    errors = []
    cursor = 0
    for shot in script.shots:
        binding = bindings.get(shot.shot_id)
        problem = _binding_problem(binding)
        if problem:
            errors.append("%s: %s" % (shot.shot_id, problem))
            continue
        frames = max(1, int(round(float(shot.duration_sec) * PIPELINE_FPS)))
        start_frame = cursor
        end_frame = cursor + frames
        shots.append({
            "shot_id": shot.shot_id,
            "start_frame": start_frame,
            "end_frame": end_frame,
            "duration_sec": float(shot.duration_sec),
            "location": shot.location,
            "time_of_day": shot.time_of_day,
            "mood": shot.mood,
            "dialogue": shot.dialogue,
            "camera": shot.camera,
            "characters": list(shot.characters),
            "bindings": binding,
        })
        cursor = end_frame

    if errors:
        raise ValueError("资产绑定不完整: %s" % "; ".join(errors))

    sections_out = os.path.join(out_dir, "sections.json")
    sections = None
    if audio_path:
        audio_abs = os.path.abspath(audio_path)
        if not os.path.isfile(audio_abs):
            raise ValueError("音频不存在: %s" % audio_abs)
        sections = {
            "song": episode,
            "audio": audio_abs,
            "fps": PIPELINE_FPS,
            "sections": [{
                "id": episode,
                "label": script.title,
                "start": 0.0,
                "end": round(cursor / float(PIPELINE_FPS), 6),
            }],
        }
        problems = validate_sections(sections)
        if problems:
            raise ValueError("生成的 sections 不合法: %s" % "; ".join(problems))

    plan = {
        "schema": PLAN_SCHEMA,
        "episode": episode,
        "title": script.title,
        "fps": PIPELINE_FPS,
        "total_frames": cursor,
        "shots": shots,
    }
    plan["fingerprint"] = _fingerprint(plan)
    os.makedirs(out_dir, exist_ok=True)
    plan_path = os.path.join(out_dir, "drama_plan.json")
    _write_json(plan_path, plan)
    if sections is None:
        return plan_path, None
    _write_json(sections_out, sections)
    return plan_path, sections_out


def build_commands(manifest_path, sections_path, song_id, mv_root=None,
                   ue_cmd=None, uproject=None):
    """返回主干校验/装配/渲染三条命令；不执行。"""
    mv_root = mv_root or _MV
    ue_cmd = ue_cmd or UE_CMD
    uproject = uproject or UPROJECT
    python = sys.executable or "python"
    verify = os.path.join(mv_root, "workflow", "s01_preprod", "handoff_verify.py")
    pipeline = os.path.join(mv_root, "ue", "pipeline.py")
    render = os.path.join(mv_root, "render_mv.py")
    return [
        '"%s" "%s" "%s"' % (python, verify, manifest_path),
        '"%s" "%s" -run=pythonscript -script="%s" -nullrhi -unattended '
        '-nopause -- --manifest "%s" --song-id "%s" --sections "%s" --mode assemble'
        % (ue_cmd, uproject, pipeline, manifest_path, song_id, sections_path),
        '"%s" "%s" --song-id "%s" --mode full' % (python, render, song_id),
    ]


def cmd_make(args):
    plan_path, sections_path = make_plan(
        args.shot_assets, args.sections, args.song_id, args.out_dir,
        audio_path=args.audio, fps=args.fps)
    print("[PLAN] %s" % plan_path)
    if sections_path:
        print("[PLAN] 主干 sections: %s" % sections_path)
    else:
        print("[PLAN] 未提供 --audio，未写 sections.json（ue/pipeline 装配前必须补）")
    print("[next] 准备真实 handoff v1 后：python %s assemble --manifest ... "
          "--sections %s --song-id %s" % (
              os.path.abspath(__file__), sections_path or "<sections.json>", args.song_id))


def cmd_assemble(args):
    sections = load_sections(args.sections)
    problems = validate_sections(sections)
    if problems:
        raise SystemExit("sections 不合法: %s" % "; ".join(problems))
    try:
        load_manifest(args.manifest)
    except (ManifestError, OSError, ValueError) as exc:
        raise SystemExit("handoff 不合法: %s" % exc)
    if args.plan and not os.path.isfile(args.plan):
        raise SystemExit("drama_plan 不存在: %s" % args.plan)
    cmds = build_commands(args.manifest, args.sections, args.song_id,
                          mv_root=args.mv_root, ue_cmd=args.ue_cmd,
                          uproject=args.uproject)
    print("[ASSEMBLE] 主干调用顺序：")
    for index, cmd in enumerate(cmds, 1):
        print("  %d) %s" % (index, cmd))
    if args.run:
        for cmd in cmds:
            print("[ASSEMBLE] RUN: %s" % cmd)
            result = subprocess.run(cmd, shell=True, cwd=args.cwd)
            if result.returncode != 0:
                raise SystemExit("命令失败，退出码 %d，阻断后续" % result.returncode)


def main():
    parser = argparse.ArgumentParser(description="短剧计划生成/主干装配")
    sub = parser.add_subparsers(dest="cmd", required=True)

    make = sub.add_parser("make")
    make.add_argument("--shot-assets", required=True)
    make.add_argument("--sections", required=True)
    make.add_argument("--song-id", required=True)
    make.add_argument("--out-dir", default="Saved/MV/Drama")
    make.add_argument("--audio", default=None)
    make.add_argument("--fps", type=int, default=PIPELINE_FPS)
    make.set_defaults(func=cmd_make)

    assemble = sub.add_parser("assemble")
    assemble.add_argument("--manifest", required=True)
    assemble.add_argument("--sections", required=True)
    assemble.add_argument("--song-id", required=True)
    assemble.add_argument("--plan", default=None)
    assemble.add_argument("--mv-root", default=_MV)
    assemble.add_argument("--cwd", default=PROJECT)
    assemble.add_argument("--ue-cmd", default=UE_CMD)
    assemble.add_argument("--uproject", default=UPROJECT)
    assemble.add_argument("--run", action="store_true")
    assemble.set_defaults(func=cmd_assemble)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()

# -*- coding: utf-8 -*-
"""单集短剧编排：小说/分镜 → 分场 → 资产匹配 → 计划 → TTS → 口型 → 阶段任务。

模块功能：只按顺序调用现成脚本，不复制任何实现；扫描（A）产出的
`scan_content_ue.py` JSON 作为输入，B 段全部走真实路径。UE 装配/渲染
复用主干 `ue/pipeline.py` / `render_mv.py`，本模块不 import unreal。
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
MV_ROOT = os.path.dirname(os.path.dirname(_HERE))
REPO = os.path.dirname(os.path.dirname(MV_ROOT))


def _abs(path):
    return path if os.path.isabs(path) else os.path.join(REPO, path)


def _script(*parts):
    return os.path.join(MV_ROOT, *parts)


def build_steps(args):
    """返回可测试的命令序列（每项是 argv list），不执行。"""
    if args.fps <= 0:
        raise ValueError("--fps 必须是正整数")
    out_dir = _abs(args.out_dir or os.path.join("Saved", "MV", "Drama", args.episode))
    sections = os.path.join(out_dir, "drama_sections.json")
    shot_assets = (_abs(args.shot_assets) if args.shot_assets
                   else os.path.join(out_dir, "shot_assets.json"))
    catalog_db = _abs(args.catalog_db) if args.catalog_db else os.path.join(
        out_dir, "drama_assets.duckdb")
    audio = _abs(args.audio) if args.audio else ""
    audio_dir = (_abs(args.audio_dir) if args.audio_dir
                 else os.path.join(out_dir, "audio"))
    lipsync_out = os.path.join(out_dir, "lipsync_manifest.json")
    sections_out = os.path.join(out_dir, "sections.json")
    plan_out = os.path.join(out_dir, "drama_plan.json")
    python = sys.executable or "python"

    steps = [[python, _script("workflow", "s01_preprod", "novel_adapters",
                              "novel_to_sections.py"),
              "--in", _abs(args.novel_agent_json), "--out", sections,
              "--fps", str(args.fps)]]

    if not args.shot_assets:
        if not args.scan_raw:
            raise ValueError("需要 --scan-raw（A 段扫描 JSON）或 --shot-assets")
        steps.append([python, _script("contract", "drama_asset_catalog.py"),
                      "build", "--raw", _abs(args.scan_raw), "--db", catalog_db])
        steps.append([python, _script("contract", "drama_asset_catalog.py"),
                      "match-script", "--sections", sections,
                      "--db", catalog_db, "--out", shot_assets])

    make = [python, _script("pipelines", "drama", "drama_handoff.py"), "make",
            "--shot-assets", shot_assets, "--sections", sections,
            "--song-id", args.episode, "--out-dir", out_dir, "--fps", "30"]
    if audio:
        make += ["--audio", audio]
    steps.append(make)

    tts = [python, _script("workflow", "s12_post", "tts_adapters", "tts_client.py"),
           "--sections", sections, "--backend", args.tts_backend,
           "--out-dir", audio_dir]
    if args.tts_mock:
        tts.append("--mock")
    steps.append(tts)

    lipsync = [python, _script("workflow", "s04_anim", "lipsync",
                              "audio_to_lipsync.py"),
               "--sections", sections, "--wav-dir", audio_dir,
               "--out", lipsync_out, "--backend", args.lipsync_backend]
    if args.allow_missing_wav:
        lipsync.append("--allow-missing-wav")
    steps.append(lipsync)

    steps.append([python, _script("workflow", "drama", "produce.py"),
                  "--plan", plan_out, "--out-dir", out_dir,
                  "--lipsync", lipsync_out])

    if args.model_handoff:
        if not audio:
            raise ValueError("--model-handoff 需要 --audio（先写主干 sections.json）")
        assemble = [python, _script("pipelines", "drama", "drama_handoff.py"), "assemble",
                    "--manifest", _abs(args.model_handoff),
                    "--sections", sections_out, "--song-id", args.episode,
                    "--plan", plan_out]
        if args.ue_cmd:
            assemble += ["--ue-cmd", _abs(args.ue_cmd)]
        if args.uproject:
            assemble += ["--uproject", _abs(args.uproject)]
        if args.run_ue:
            assemble.append("--run")
        steps.append(assemble)
    return steps


def main():
    parser = argparse.ArgumentParser(description="短剧单集数据链编排")
    parser.add_argument("--novel-agent-json", required=True,
                        help="story-shot-agent / drama-skills 输出 JSON")
    parser.add_argument("--episode", default="ep01")
    parser.add_argument("--out-dir", default="")
    parser.add_argument("--fps", type=int, default=24, help="分场源帧率（默认 24）")
    parser.add_argument("--scan-raw", default="",
                        help="A 段 scan_content_ue.py 输出；与 --shot-assets 二选一")
    parser.add_argument("--shot-assets", default="", help="已有匹配结果（跳过 build/match）")
    parser.add_argument("--catalog-db", default="")
    parser.add_argument("--audio", default="", help="整集音频；提供后写主干 sections.json")
    parser.add_argument("--tts-backend", default="indextts")
    parser.add_argument("--tts-mock", action="store_true")
    parser.add_argument("--audio-dir", default="")
    parser.add_argument("--lipsync-backend", default="metahuman")
    parser.add_argument("--allow-missing-wav", action="store_true")
    parser.add_argument("--model-handoff", default="",
                        help="真实 Blender→UE handoff v1；提供则追加主干装配命令")
    parser.add_argument("--ue-cmd", default="")
    parser.add_argument("--uproject", default="")
    parser.add_argument("--run-ue", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    try:
        steps = build_steps(args)
    except ValueError as exc:
        raise SystemExit(str(exc))

    for step in steps:
        print("[run] " + subprocess.list2cmdline(step))
        if args.dry_run:
            continue
        subprocess.run(step, cwd=REPO, check=True)
    print("[done] 数据链%s；UE 烘焙口型后用 render_mv.py --mode full 出片"
          % ("（dry-run，未执行）" if args.dry_run else "完成"))


if __name__ == "__main__":
    main()

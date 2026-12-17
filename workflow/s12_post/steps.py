# -*- coding: utf-8 -*-
"""s12 后期: S12 合成/字幕/交付 steps.py。

模块功能：外部视频合成的四动作分发（validate/inspect/correct/fix）。
纯 Python 数据工具：生成 SRT、合成清单、交付清单；不执行 ffmpeg、不改画面。
"""
from __future__ import annotations

import os
import sys

_SETUP = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _SETUP not in sys.path:
    sys.path.insert(0, _SETUP)

from workflow._runner.core import step               # noqa: E402
from ue.report import VERDICT_PASS, VERDICT_FAIL     # noqa: E402
from workflow.s12_post import compositor, subtitle, deliver  # noqa: E402
from contract.paths import PROJECT                    # noqa: E402

OUTPUT_ROOT = os.path.join(PROJECT, "Saved", "MV", "Render")
CONFIG_ROOT = os.path.join(_SETUP, "config")


@step("S12", "后期", "序列帧合成/字幕/交付配置完整", scene=None)
def s12_post(c):
    args = c.get("args") or {}
    song = args.get("song") or os.environ.get("MV_SONG_ID", "mv_001_neon")
    seq_dir = args.get("seq_dir") or os.path.join(OUTPUT_ROOT, song)
    out_dir = args.get("out_dir") or os.path.join(PROJECT, "Saved", "MV", "Output", song)

    def inspect(c):
        ok, detail = compositor.validate_sequence(seq_dir)
        srt = os.path.join(CONFIG_ROOT, song, "subtitle.srt")
        return VERDICT_PASS, {"song": song, "seq_dir": seq_dir,
                              "sequence": detail, "sequence_ok": ok,
                              "srt": srt if os.path.isfile(srt) else None,
                              "out_dir": out_dir}

    def validate(c):
        data = inspect(c)[1]
        if not data["sequence_ok"]:
            return VERDICT_FAIL, {"error": "序列帧不完整", **data}
        if not data["srt"]:
            return VERDICT_FAIL, {"error": "字幕未生成，先跑 correct", **data}
        return VERDICT_PASS, data

    def correct(c):
        """生成字幕 + 合成清单 + 交付清单（不执行 ffmpeg）。"""
        srt = subtitle.write_srt(song, config_root=CONFIG_ROOT)
        compose_path, compose = compositor.write_compose_manifest(
            song, seq_dir, os.path.join(out_dir, song + "_master.mov"),
            expect_frames=args.get("expect_frames"))
        deliver_path, _ = deliver.write_delivery_manifest(
            song, compose["output"], out_dir,
            profiles=tuple(args.get("profiles") or ("master", "h264")))
        return VERDICT_PASS, {"srt": srt, "compose_manifest": compose_path,
                              "delivery_manifest": deliver_path,
                              "sequence_ok": compose["sequence_ok"]}

    def fix(c):
        return correct(c)

    return {"validate": validate, "inspect": inspect,
            "correct": correct, "fix": fix}

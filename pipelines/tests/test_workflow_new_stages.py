# -*- coding: utf-8 -*-
"""新增阶段纯数据模块回归测试（s06 PCG / s07 FX / s12 后期，不 import unreal）。

模块功能：验证三阶段配置生成与门禁逻辑：预算/种子、单一特效/maxLum、SRT/合成/交付命令。
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest

_MV = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _MV not in sys.path:
    sys.path.insert(0, _MV)

from workflow.s06_pcg import proc_gen      # noqa: E402
from workflow.s07_fx import fx_artist      # noqa: E402
from workflow.s12_post import compositor, subtitle, deliver  # noqa: E402


class TestPCG(unittest.TestCase):
    def test_valid_scatter(self):
        ok, errs, total = proc_gen.validate_scatter([
            {"count": 100, "seed": 42, "bounds": [0, 500]},
        ])
        self.assertTrue(ok, errs)
        self.assertEqual(total, 100)

    def test_budget_and_seed_gate(self):
        ok, errs, _ = proc_gen.validate_scatter([
            {"count": 30000, "seed": 42, "bounds": [0, 500]},
        ], budget=20000)
        self.assertFalse(ok)
        self.assertTrue(any("预算" in e for e in errs))
        ok, errs, _ = proc_gen.validate_scatter([{"count": 10, "bounds": [0, 5]}])
        self.assertFalse(ok)
        self.assertTrue(any("seed" in e for e in errs))


class TestFX(unittest.TestCase):
    def test_single_demand_per_slot(self):
        ok, errs = fx_artist.validate_slots([
            {"slot": "A", "demand": "glow"}, {"slot": "B", "demand": "glow"},
        ])
        self.assertFalse(ok)
        self.assertTrue(any("多个槽位" in e for e in errs))

    def test_maxlum_gate(self):
        ok, errs = fx_artist.validate_slots([
            {"slot": "A", "demand": "glow", "max_lum": 160},
        ])
        self.assertFalse(ok)
        self.assertTrue(any("max_lum" in e for e in errs))

    def test_build_config_ok(self):
        d = fx_artist.build_config("test", ["glow", "sparks"])
        self.assertTrue(d["valid"], d["errors"])
        self.assertEqual(len(d["fx"]), 2)


class TestPost(unittest.TestCase):
    def test_srt_time(self):
        self.assertEqual(subtitle._srt_time(0), "00:00:00,000")
        self.assertEqual(subtitle._srt_time(65.25), "00:01:05,250")

    def test_build_srt(self):
        srt = subtitle.build_srt([
            {"t": 0, "line": "第一句"},
            {"t": 2.5, "line": "第二句"},
        ])
        self.assertIn("1\n00:00:00,000 --> 00:00:02,500", srt)
        self.assertIn("第二句", srt)

    def test_validate_sequence_empty(self):
        ok, d = compositor.validate_sequence(tempfile.gettempdir() + "/_no_such_seq_dir_")
        self.assertFalse(ok)
        self.assertIn("error", d)

    def test_ffmpeg_args(self):
        args = compositor.build_ffmpeg_args("/seq", "/out.mp4", fps=30)
        self.assertEqual(args[0], "ffmpeg")
        self.assertIn("-framerate", args)
        self.assertIn("30", args)

    def test_delivery_manifest(self):
        with tempfile.TemporaryDirectory() as td:
            path, data = deliver.write_delivery_manifest("t", "/src.mov", td)
            self.assertTrue(os.path.isfile(path))
            self.assertEqual(len(data["jobs"]), 2)
            self.assertIn("prores_ks", " ".join(data["jobs"][0]["ffmpeg_args"]))


if __name__ == "__main__":
    unittest.main()

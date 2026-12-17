# -*- coding: utf-8 -*-
"""歌曲驱动 MV 编排器契约测试：阶段计划、失败即停、跳过、dry、真实分派。"""
import io
import os
import sys
import unittest
from contextlib import redirect_stderr

_MV = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _MV not in sys.path:
    sys.path.insert(0, _MV)

from pipelines.orchestration import mv_pipeline_song as songpipe


class TestMainDispatch(unittest.TestCase):
    def test_default_stop_after_is_s4(self):
        calls = []

        def fake(song, stage):
            calls.append(stage)
            return True

        rc = songpipe.main(["--song", "彩虹节拍"], run_stage=fake)
        self.assertEqual(rc, 0)
        self.assertEqual(calls, ["S0", "S1", "S2", "S3", "S4"])

    def test_stop_after_s4_runs_exact_stages(self):
        calls = []

        def fake(song, stage):
            calls.append((song, stage))
            return True

        rc = songpipe.main(["--song", "彩虹节拍", "--stop-after", "S4"], run_stage=fake)
        self.assertEqual(rc, 0)
        self.assertEqual(calls, [("彩虹节拍", s) for s in ("S0", "S1", "S2", "S3", "S4")])

    def test_failure_at_s2_stops_before_s3(self):
        calls = []

        def fake(song, stage):
            calls.append(stage)
            return stage != "S2"

        rc = songpipe.main(["--song", "彩虹节拍", "--stop-after", "S6"], run_stage=fake)
        self.assertEqual(rc, 1)
        self.assertEqual(calls, ["S0", "S1", "S2"])
        self.assertNotIn("S3", calls)

    def test_skip_removes_stages_from_plan(self):
        calls = []

        def fake(song, stage):
            calls.append(stage)
            return True

        rc = songpipe.main(
            ["--song", "彩虹节拍", "--stop-after", "S4", "--skip", "S1,S3"],
            run_stage=fake)
        self.assertEqual(rc, 0)
        self.assertEqual(calls, ["S0", "S2", "S4"])

    def test_dry_does_not_call_runner(self):
        def fake(song, stage):
            self.fail("dry run must not execute stages")

        rc = songpipe.main(["--song", "彩虹节拍", "--dry"], run_stage=fake)
        self.assertEqual(rc, 0)

    def test_unknown_stage_rejected_by_argparse(self):
        with redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as ctx:
                songpipe.main(["--song", "彩虹节拍", "--stop-after", "S9"])
        self.assertEqual(ctx.exception.code, 2)


class TestRealDispatch(unittest.TestCase):
    def test_s0_validates_real_sections(self):
        self.assertTrue(songpipe.dispatch_stage("彩虹节拍", "S0"))

    def test_s1_validates_real_preset(self):
        self.assertTrue(songpipe.dispatch_stage("彩虹节拍", "S1"))

    def test_s5_s6_are_skipped_by_design(self):
        for stage in ("S5", "S6"):
            self.assertTrue(songpipe.dispatch_stage("彩虹节拍", stage))

    def test_unknown_song_fails_s0(self):
        self.assertFalse(songpipe.dispatch_stage("不存在的歌", "S0"))


if __name__ == "__main__":
    unittest.main()

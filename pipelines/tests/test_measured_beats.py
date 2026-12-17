# -*- coding: utf-8 -*-
"""实测 BPM -> sections.beats 桥接契约测试（不依赖音频/UE）。"""
import os
import sys
import unittest

_MV = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_PREPROD = os.path.join(_MV, "workflow", "s01_preprod")
for _p in (_MV, _PREPROD):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import suno_parse  # noqa: E402
from mv_sections import split_shots  # noqa: E402


PLAN = {"bpm": 123.4, "fps": 30, "beats": [
    {"marker": "beat_001", "frame": 0},
    {"marker": "beat_002", "frame": 15},
    {"marker": "beat_003", "frame": 29},
]}


class TestMeasuredBeats(unittest.TestCase):
    def test_attach_format(self):
        d = {"song": "t", "fps": 30, "sections": []}
        suno_parse.attach_measured_beats(d, PLAN)
        self.assertAlmostEqual(d["bpm"], 123.4)
        self.assertEqual(d["beats"]["beats"], [0, 15, 29])
        self.assertAlmostEqual(d["beats"]["frame_interval"], 30 * 60.0 / 123.4)

    def test_does_not_overwrite_existing(self):
        d = {"fps": 30, "beats": {"beats": [1, 2]}}
        suno_parse.attach_measured_beats(d, PLAN)
        self.assertEqual(d["beats"]["beats"], [1, 2])

    def test_bad_plan_is_noop(self):
        d = {"fps": 30}
        suno_parse.attach_measured_beats(d, {"bpm": 0, "beats": []})
        self.assertNotIn("beats", d)

    def test_consumed_by_split_shots(self):
        d = {"fps": 30, "sections": []}
        suno_parse.attach_measured_beats(d, PLAN)
        shots = split_shots(100, 2, d["beats"]["frame_interval"],
                            beats=d["beats"]["beats"], sec_start=0)
        self.assertTrue(shots)
        self.assertEqual(shots[0][0], 0)
        self.assertEqual(shots[-1][1], 100)


if __name__ == "__main__":
    unittest.main()

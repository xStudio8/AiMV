# -*- coding: utf-8 -*-
"""mv_assemble_sequence 纯计算层单测（bar_to_frame / validate_plan）。

只测不依赖 unreal 的部分；run()/CONFIG 的环境变量逻辑不在覆盖范围内。
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "ue"))

import mv_assemble_sequence as asm  # noqa: E402

BPM, FIRST_DOWNBEAT, BPB = 118, 0.512, 4


def analysis(duration_sec=70.0):
    return {"bpm": BPM, "first_downbeat_sec": FIRST_DOWNBEAT,
            "beats_per_bar": BPB, "duration_sec": duration_sec}


class TestBarToFrame(unittest.TestCase):
    def test_bar33_hand_computed(self):
        # beat = 32*4 = 128; t = 0.512 + 128*60/118 = 65.5967... × 30 = 1967.902... → 1968
        self.assertEqual(asm.bar_to_frame(33, BPM, FIRST_DOWNBEAT, BPB), 1968)

    def test_bar1(self):
        self.assertEqual(asm.bar_to_frame(1, BPM, FIRST_DOWNBEAT, BPB),
                         round(FIRST_DOWNBEAT * asm.FPS))  # 15

    def test_independent_points(self):
        for n in (2, 10, 33, 100):
            self.assertEqual(
                asm.bar_to_frame(n, BPM, FIRST_DOWNBEAT, BPB),
                round((FIRST_DOWNBEAT + (n - 1) * BPB * 60.0 / BPM) * asm.FPS))


class TestValidatePlan(unittest.TestCase):
    def test_valid_plans(self):
        sel = {
            "dance_plan": [{"anim": "A", "start_bar": 1, "end_bar": 33, "play_rate": 1.0}],
            "shot_plan": [{"cam_tag": "Close", "start_bar": 1, "end_bar": 9}],
            "fx_plan": [{"preset": "PRE_FX", "start_bar": 9, "end_bar": 17}],
            "pp_plan": [],
            "light_plan": [{"preset": "PRE_L", "start_bar": 1, "end_bar": 29}],
        }
        checked = asm.validate_plan(analysis(), sel)
        self.assertEqual(len(checked), 4)
        for kind, item, f0, f1 in checked:
            self.assertTrue(0 <= f0 < f1 <= 70 * asm.FPS, (kind, f0, f1))

    def test_start_bar_below_one(self):
        sel = {"dance_plan": [{"start_bar": 0, "end_bar": 3}]}
        with self.assertRaises(asm.PlanError):
            asm.validate_plan(analysis(), sel)

    def test_degenerate_range(self):
        sel = {"dance_plan": [{"start_bar": 3, "end_bar": 3}]}
        with self.assertRaises(asm.PlanError):
            asm.validate_plan(analysis(), sel)

    def test_exceeds_audio_total(self):
        # bar 9999 远超 duration_sec=70 的 2100 帧
        sel = {"dance_plan": [{"start_bar": 1, "end_bar": 9999}]}
        with self.assertRaises(asm.PlanError):
            asm.validate_plan(analysis(), sel)

    def test_missing_duration_skips_total_cap(self):
        sel = {"dance_plan": [{"start_bar": 1, "end_bar": 9999}],
               "shot_plan": [], "fx_plan": [], "pp_plan": [], "light_plan": []}
        a = analysis()
        del a["duration_sec"]
        checked = asm.validate_plan(a, sel)  # 不抛异常
        self.assertEqual(len(checked), 1)


    def test_missing_plan_key_raises(self):
        # 缺键必须在纯计算校验层就抛 PlanError，而不是装配中段才 KeyError
        analysis = {"bpm": 118, "first_downbeat_sec": 0.512, "beats_per_bar": 4, "duration_sec": 70.0}
        selection = {"dance_plan": [], "shot_plan": []}  # 缺 fx/pp/light
        with self.assertRaises(asm.PlanError):
            asm.validate_plan(analysis, selection)


if __name__ == "__main__":
    unittest.main()

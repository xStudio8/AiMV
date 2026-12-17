# -*- coding: utf-8 -*-
"""contract/shot_plan.py 纯函数单测。"""
import copy
import unittest

from contract.shot_plan import (
    beats_for_energy,
    plan_section_shots,
    plan_song_shots,
    role,
    validate_plan,
)


def _sections():
    return {
        "fps": 30,
        "bpm": 120,
        "sections": [
            {"id": "Intro", "start": 0, "end": 10, "cam": "MV_Cam_Wide", "light": "cold"},
            {"id": "Verse1", "start": 10, "end": 20, "cam": "MV_Cam_Side", "energy": 3},
            {"id": "Chorus1", "start": 20, "end": 30, "cam": "MV_Cam_Close", "energy": 5},
            {"id": "Outro", "start": 30, "end": 40, "cam": "MV_Cam_Wide", "light": "cold"},
        ],
    }


class ShotPlanTests(unittest.TestCase):
    def test_beats_for_energy(self):
        self.assertEqual(beats_for_energy(1), 8)
        self.assertEqual(beats_for_energy(2), 8)
        self.assertEqual(beats_for_energy(3), 4)
        self.assertEqual(beats_for_energy(5), 2)
        self.assertIsNone(beats_for_energy(None))
        for bad in (0, 6, 9, True, "x", float("nan")):
            self.assertEqual(beats_for_energy(bad), 8)

    def test_role_fallback_and_prefix(self):
        self.assertEqual(role({}), "verse")
        self.assertEqual(role({"id": ""}), "verse")
        self.assertEqual(role({"id": "123"}), "verse")
        self.assertEqual(role({"id": "Chorus1"}), "chorus")
        self.assertEqual(role({"label": "PreChorus2"}), "prechorus")
        self.assertEqual(role({"id": "instrumental"}), "verse")

    def test_section_energy_priority_and_anchor(self):
        sec = {"id": "Chorus1", "start": 0, "end": 10, "light": "cold",
               "energy": 5, "cam": "MV_Cam_Wide"}
        shots = plan_section_shots(sec, length=480, fps=30, bpm=120)
        self.assertGreater(len(shots), 1)
        self.assertEqual(shots[0][0], 0)
        self.assertEqual(shots[-1][1], 480)
        self.assertEqual(shots[0][2], "MV_Cam_Wide")

    def test_cold_single_shot(self):
        sec = {"id": "Intro", "start": 0, "end": 10, "light": "cold",
               "cam": "MV_Cam_Wide"}
        shots = plan_section_shots(sec, length=300, fps=30, bpm=120)
        self.assertEqual(shots, [(0, 300, "MV_Cam_Wide")])

    def test_beat_grid_snaps_to_frames(self):
        sec = {"id": "Verse1", "start": 0, "end": 10, "energy": 3,
               "cam": "MV_Cam_Side"}
        shots = plan_section_shots(sec, length=240, fps=30, bpm=120,
                                   beats=[0, 15, 30, 45, 60, 75, 90, 105, 120,
                                          135, 150, 165, 180, 195, 210, 225, 240])
        self.assertEqual(shots[0][0], 0)
        self.assertEqual(shots[-1][1], 240)
        self.assertTrue(all(f1 > f0 for f0, f1, _ in shots))

    def test_song_tiles_without_overlap(self):
        cuts = plan_song_shots(_sections())
        self.assertEqual(cuts[0]["start_frame"], 0)
        self.assertEqual(cuts[-1]["end_frame"], 1200)
        for left, right in zip(cuts, cuts[1:]):
            self.assertEqual(left["end_frame"], right["start_frame"])
        self.assertIn("Intro", {c["section_id"] for c in cuts})
        self.assertIn("Chorus1", {c["section_id"] for c in cuts})

    def test_frame_end_crop(self):
        cuts = plan_song_shots(_sections(), frame_end=1000)
        self.assertEqual(cuts[0]["start_frame"], 0)
        self.assertEqual(cuts[-1]["end_frame"], 1000)
        self.assertTrue(all(c["end_frame"] <= 1000 for c in cuts))

    def test_deterministic(self):
        self.assertEqual(plan_song_shots(_sections()), plan_song_shots(_sections()))

    def test_validate_plan(self):
        cuts = plan_song_shots(_sections())
        self.assertEqual(validate_plan(cuts, 0, 1200), [])
        self.assertTrue(validate_plan([], 0, 1200))

        gap = copy.deepcopy(cuts)
        gap[1]["start_frame"] += 1
        self.assertTrue(validate_plan(gap, 0, 1200))

        overlap = copy.deepcopy(cuts)
        overlap[1]["start_frame"] -= 1
        self.assertTrue(validate_plan(overlap, 0, 1200))

        bad_cam = copy.deepcopy(cuts)
        bad_cam[0]["camera"] = "MV_Cam_Unknown"
        self.assertTrue(validate_plan(bad_cam, 0, 1200))


if __name__ == "__main__":
    unittest.main()

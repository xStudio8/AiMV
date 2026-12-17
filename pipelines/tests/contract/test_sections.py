# -*- coding: utf-8 -*-
import os
import sys
import unittest

_MV = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
if _MV not in sys.path:
    sys.path.insert(0, _MV)

from contract import paths, sections  # noqa: E402


def _song(**kw):
    base = {
        "song": "彩虹节拍",
        "audio": "/Game/MV/Music/彩虹节拍音频",
        "fps": 30,
        "bpm": 120,
        "transition_frames": 8,
        "sections": [
            {"id": "Intro", "start": 0.0, "end": 15.0, "cam": "MV_Cam_Wide"},
            {"id": "Verse1", "start": 15.0, "end": 50.0, "cam": "MV_Cam_Side"},
        ],
    }
    base.update(kw)
    return base


class TestValidate(unittest.TestCase):
    def test_valid_song_has_no_errors(self):
        self.assertEqual(sections.validate(_song()), [])

    def test_missing_audio_is_an_error(self):
        d = _song()
        del d["audio"]
        self.assertIn("missing top-level field: audio", sections.validate(d))

    def test_gap_between_sections_is_an_error(self):
        d = _song()
        d["sections"][1]["start"] = 16.0
        self.assertTrue(any("gap" in e for e in sections.validate(d)))

    def test_duplicate_id_is_an_error(self):
        d = _song()
        d["sections"][1]["id"] = "Intro"
        self.assertTrue(any("duplicate" in e for e in sections.validate(d)))

    def test_beats_must_be_nonempty_ints(self):
        d = _song()
        d["beats"] = {"bpm": 120, "frame_interval": 15, "beats": []}
        self.assertTrue(any("beats" in e for e in sections.validate(d)))

    def test_section_shorter_than_one_frame_is_an_error(self):
        d = _song()
        d["sections"] = [
            {"id": "Intro", "start": 0.0, "end": 0.01, "cam": "MV_Cam_Wide"},
        ]
        self.assertTrue(any("shorter than 1 frame" in e
                            for e in sections.validate(d)))


class TestFrames(unittest.TestCase):
    def test_to_frames_uses_fps(self):
        self.assertEqual(sections.to_frames(_song()),
                         [("Intro", 0, 450), ("Verse1", 450, 1500)])

    def test_section_length_subtracts_transition(self):
        self.assertEqual(sections.section_length_frames(_song(), 450, 1500), 1058)

    def test_split_shots_covers_whole_length(self):
        shots = sections.split_shots(120, 4, 15.0)
        self.assertEqual(shots[0][0], 0.0)
        self.assertEqual(shots[-1][1], 120.0)
        self.assertEqual(len(shots), 2)


class TestPaths(unittest.TestCase):
    def test_sections_json_points_at_workflow(self):
        self.assertTrue(paths.SECTIONS_JSON.endswith(
            os.path.join("workflow", "s01_preprod", "examples", "sections.json")))
        self.assertTrue(os.path.exists(paths.SECTIONS_JSON))

    def test_master_seq_name_strips_prefix_and_apose(self):
        self.assertEqual(sections.master_seq_path("歌", "/Game/A/SK_lanruo_Apose"),
                         "/Game/MV/Sequences/歌/Sections/MV_Master_lanruo")


if __name__ == "__main__":
    unittest.main()

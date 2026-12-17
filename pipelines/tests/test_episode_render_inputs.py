# -*- coding: utf-8 -*-
"""016 契约渲染参数提取与校验的 mock 单测（不启动 UE）。"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MV = os.path.dirname(os.path.dirname(HERE))
if MV not in sys.path:
    sys.path.insert(0, MV)

from contract.episode_render_inputs import (
    count_expected_frames,
    episode_seq_path,
    extract_render_params,
)


def _base_episode(**over):
    ep = {
        "episode_id": "T001",
        "fps": 30,
        "resolution": [1280, 720],
        "map": "/Game/MV/Maps/MV_Stage_rainbow",
        "shots": [
            {"shot_id": "A", "cut_start": 0, "cut_end": 90,
             "camera": {"fov": 50, "loc": [0, 0, 0], "rot": [0, 0, 0]}},
        ],
    }
    ep.update(over)
    return ep


class ExtractRenderParamsTest(unittest.TestCase):
    def test_happy_path(self):
        params, errors = extract_render_params(_base_episode(), seq_display_rate=30)
        self.assertEqual(errors, [])
        self.assertEqual(params["seq_path"], "/Game/MV/Sequences/T001/EP_T001")
        self.assertEqual(params["frame_start"], 0)
        self.assertEqual(params["frame_end"], 90)
        self.assertEqual(params["out_dir_name"], "T001")

    def test_fps_mismatch_fails(self):
        _, errors = extract_render_params(_base_episode(), seq_display_rate=24)
        self.assertTrue(any("不一致" in e for e in errors))

    def test_bad_resolution_fails(self):
        _, errors = extract_render_params(_base_episode(resolution=[1280]))
        self.assertTrue(any("resolution" in e for e in errors))

    def test_bad_map_fails(self):
        _, errors = extract_render_params(_base_episode(map="MV_Stage_rainbow"))
        self.assertTrue(any("map" in e for e in errors))

    def test_empty_shots_fails(self):
        _, errors = extract_render_params(_base_episode(shots=[]))
        self.assertTrue(any("shots" in e for e in errors))

    def test_multi_shot_frame_end_is_max(self):
        ep = _base_episode(shots=[
            {"shot_id": "A", "cut_start": 0, "cut_end": 90,
             "camera": {"fov": 50, "loc": [0, 0, 0], "rot": [0, 0, 0]}},
            {"shot_id": "B", "cut_start": 90, "cut_end": 300,
             "camera": {"fov": 50, "loc": [0, 0, 0], "rot": [0, 0, 0]}},
        ])
        params, errors = extract_render_params(ep)
        self.assertEqual(errors, [])
        self.assertEqual(params["frame_end"], 300)

    def test_expected_frames_exclusive_end(self):
        params, _ = extract_render_params(_base_episode())
        self.assertEqual(count_expected_frames(params), 90)


class SeqPathTest(unittest.TestCase):
    def test_naming_matches_builder(self):
        # 与 ue/build_from_json.py 的序列命名口径一致（shot_id 贯穿）
        self.assertEqual(episode_seq_path("T001"), "/Game/MV/Sequences/T001/EP_T001")


if __name__ == "__main__":
    unittest.main()

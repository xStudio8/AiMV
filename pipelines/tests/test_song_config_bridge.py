# -*- coding: utf-8 -*-
"""歌曲配置桥接回归测试（纯 Python，不 import unreal）。

模块功能：验证 config/<song_id>/*.json → UE 原语入参的映射正确，
包括无效角色路径回退、PPV 字段映射与 BPM/镜头解析。
"""
from __future__ import annotations

import os
import sys
import unittest

_MV = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _MV not in sys.path:
    sys.path.insert(0, _MV)

from ue import song_config_bridge as B  # noqa: E402


class TestBridge(unittest.TestCase):
    SONG = "rock_fushi"

    def test_load_all_11(self):
        cfg = B.load(self.SONG)
        self.assertEqual(len(cfg), 11, sorted(cfg.keys()))

    def test_character_invalid_ada_path_fallback(self):
        c = B.character_cfg(self.SONG)
        self.assertTrue(c["CHAR_MESH"].startswith("/Game/"))
        self.assertNotIn("/MetaHumanSample/", c["CHAR_MESH"])
        self.assertIn("SKM_", c["CHAR_MESH"])

    def test_lighting_cfg(self):
        c = B.lighting_cfg(self.SONG)
        self.assertTrue(c["LIGHTING"]["enabled"])
        self.assertIn("key", c["LIGHTING"])
        self.assertEqual(len(c["LIGHTING"]["key"]["color"]), 3)

    def test_camera_cfg(self):
        c = B.camera_cfg(self.SONG, 8640)
        self.assertEqual(len(c["CAMERAS"]), 4)
        self.assertGreater(c["BPM"], 0)
        for cam in c["CAMERAS"]:
            self.assertEqual(len(cam["loc"]), 3)

    def test_camera_cfg_prefers_top_level_director_fields(self):
        lock = B.load("rainbow")["camera_lock"]
        cams = B.camera_cfg("rainbow", 6426)["CAMERAS"]
        self.assertEqual(len(cams), len(lock["shots"]))
        for shot, cam in zip(lock["shots"], cams):
            self.assertEqual(cam["loc"], tuple(float(x) for x in shot["loc"]))
            self.assertAlmostEqual(cam["yaw"], float(shot["rot"][1]))
            self.assertAlmostEqual(cam["focal"], float(shot["fov"]))

    def test_pp_cfg_maps_to_ue_names(self):
        d = B.pp_cfg(self.SONG)
        self.assertIn("bloom_intensity", d)
        self.assertIn("color_saturation", d)
        # 审计补齐：color_gain/shadows/highlights 等不能漏映射
        for key in ("color_gain", "color_shadows", "color_highlights",
                    "color_gamma", "color_offset", "motion_blur_max"):
            self.assertIn(key, d, "PPV 映射遗漏 %s" % key)
        self.assertTrue(all(not k[0].isupper() for k in d), sorted(d.keys()))

    def test_camera_frames_follow_duration(self):
        """审计回归：帧数必须按每首歌时长计算，不得硬编码 8640。"""
        for song in ("rock_fushi", "shuidiao_shikong2", "xiaoyao_jianxian"):
            suno = B.load(song)["suno_style"]
            total = int(float(suno["duration_sec"]) * int(suno.get("fps", 30)))
            self.assertEqual(B.camera_cfg(song, total)["MAX_SHOT_FRAMES"], total)
        self.assertNotEqual(
            int(float(B.load("shuidiao_shikong2")["suno_style"]["duration_sec"]) * 30),
            8640)

    def test_music_path(self):
        d = B.music_path(self.SONG)
        self.assertTrue(d["MUSIC"].startswith("/Game/MV/Music/"))


if __name__ == "__main__":
    unittest.main()

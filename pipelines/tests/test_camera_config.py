# -*- coding: utf-8 -*-
"""camera_lock 字段优先级：顶层导演值必须覆盖旧 transform。"""
import os
import sys
import unittest

_MV = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _MV not in sys.path:
    sys.path.insert(0, _MV)

from ue.camera_config import shot_transform  # noqa: E402


class ShotTransformTest(unittest.TestCase):
    def test_top_level_wins_over_stale_transform(self):
        shot = {"loc": [1, 2, 3], "rot": [-9.8, -90.0, 0.0], "fov": 52.7,
                "transform": {"loc": [9, 9, 9], "rot": [0, -93.0, 0.0],
                              "fov": 35.0}}
        self.assertEqual(shot_transform(shot),
                         ([1, 2, 3], [-9.8, -90.0, 0.0], 52.7))

    def test_transform_is_fallback(self):
        shot = {"transform": {"loc": [9, 9, 9], "rot": [0, 90, 0], "fov": 35}}
        self.assertEqual(shot_transform(shot), ([9, 9, 9], [0, 90, 0], 35))

    def test_defaults_when_both_missing(self):
        loc, rot, fov = shot_transform({})
        self.assertEqual(loc, (0.0, -400.0, 170.0))
        self.assertEqual(rot, (0.0, 90.0, 0.0))
        self.assertEqual(fov, 35.0)


if __name__ == "__main__":
    unittest.main()

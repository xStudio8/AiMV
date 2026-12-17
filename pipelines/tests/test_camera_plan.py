# -*- coding: utf-8 -*-
"""s09 相机兼容层单测 (纯函数, 不依赖 unreal)。"""
import importlib
import os
import sys
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))

_unreal = types.ModuleType("unreal")
setattr(_unreal, "MovieSceneCameraCutTrack", object)
setattr(_unreal, "MovieScene3DTransformTrack", object)

_mv_common = types.ModuleType("mv_common")
for _name, _value in {
    "SEQX": None, "TRKX": None, "get_world": None,
    "log": lambda *a, **k: None,
    "step": lambda *a, **k: (lambda fn: fn),
}.items():
    setattr(_mv_common, _name, _value)

sys.modules.pop("workflow.s09_camera.build", None)
with mock.patch.dict(sys.modules, {"unreal": _unreal, "mv_common": _mv_common}):
    _build = importlib.import_module("workflow.s09_camera.build")
    _beats_for_energy = _build._beats_for_energy
    _role = _build._role
    plan_section_shots = _build.plan_section_shots
sys.modules.pop("workflow.s09_camera.build", None)


class CameraPlanTests(unittest.TestCase):
    def test_energy_density(self):
        self.assertEqual(_beats_for_energy(1), 8)
        self.assertEqual(_beats_for_energy(2), 8)
        self.assertEqual(_beats_for_energy(3), 4)
        self.assertEqual(_beats_for_energy(5), 2)
        self.assertEqual(_beats_for_energy(10), 8)

    def test_energy_priority_over_light(self):
        sec = {"id": "Chorus1", "start": 0, "end": 10, "light": "warm", "energy": 1}
        shots = plan_section_shots(sec, length=240, fps=30, bpm=89)
        self.assertTrue(all(f1 - f0 > 60 for f0, f1, _ in shots), shots)

    def test_role_cam_pool(self):
        sec = {"id": "Chorus1", "start": 0, "end": 10, "light": "warm", "energy": 5,
               "cam": "MV_Cam_Wide"}
        shots = plan_section_shots(sec, length=240, fps=30, bpm=89)
        self.assertTrue(all(c in ("MV_Cam_Close", "MV_Cam_Side", "MV_Cam_Wide")
                            for _, _, c in shots), shots)
        self.assertEqual(shots[0][2], "MV_Cam_Wide")
        bridge = {"id": "Bridge", "start": 0, "end": 10, "light": "cold", "energy": 2}
        shots_b = plan_section_shots(bridge, length=240, fps=30, bpm=89)
        self.assertTrue(all(c == "MV_Cam_High" for _, _, c in shots_b), shots_b)

    def test_return_shape_compat(self):
        sec = {"id": "Verse1", "start": 0, "end": 10, "light": "neutral", "energy": 4}
        shots = plan_section_shots(sec, length=300, fps=30, bpm=89)
        self.assertTrue(all(isinstance(t, tuple) and len(t) == 3 for t in shots))
        self.assertEqual(shots[0][0], 0)
        self.assertEqual(shots[-1][1], 300)
        old = {"id": "Intro", "start": 0, "end": 10, "light": "cold", "cam": "MV_Cam_Wide"}
        shots_old = plan_section_shots(old, length=300, fps=30, bpm=89)
        self.assertEqual(shots_old, [(0, 300, "MV_Cam_Wide")])

    def test_role_fallback(self):
        self.assertEqual(_role({}), "verse")
        self.assertEqual(_role({"id": "Chorus1"}), "chorus")


if __name__ == "__main__":
    unittest.main()

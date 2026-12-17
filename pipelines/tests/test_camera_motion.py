# -*- coding: utf-8 -*-
"""相机旋转顺序与运动轨关键帧回归（纯 Python，不 import real unreal）。"""
import math
import os
import sys
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
MV = os.path.dirname(os.path.dirname(HERE))
if MV not in sys.path:
    sys.path.insert(0, MV)

import ue.build_from_json as _build  # noqa: E402
from ue.build_from_json import (  # noqa: E402
    _bind_camera, _camera_forward, _movement_keys, _orbit_center,
    _write_camera_movement,
)


class FakeVector:
    def __init__(self, x=0.0, y=0.0, z=0.0):
        self.x, self.y, self.z = x, y, z


class FakeRotator:
    def __init__(self, roll=0.0, pitch=0.0, yaw=0.0):
        self.roll, self.pitch, self.yaw = roll, pitch, yaw


class FakeComponent:
    def __init__(self):
        self.focus_settings = types.SimpleNamespace(focus_method=None)

    def set_editor_property(self, name, value):
        setattr(self, name, value)


class FakeCamera:
    def __init__(self):
        self.loc = FakeVector()
        self.rot = FakeRotator()

    def set_actor_location_and_rotation(self, loc, rot, sweep, teleport):
        self.loc, self.rot = loc, rot

    def get_cine_camera_component(self):
        return FakeComponent()


class FakeUnreal:
    Vector = FakeVector
    Rotator = FakeRotator
    CineCameraActor = object
    CameraFocusMethod = types.SimpleNamespace(DISABLE=object())
    MovieScene3DTransformTrack = object
    FrameNumber = staticmethod(lambda f: f)
    log = staticmethod(lambda msg: None)


class FakeChannel:
    def __init__(self):
        self.keys = []

    def add_key(self, frame, value):
        self.keys.append((frame, value))


class FakeSection:
    def __init__(self, n_channels=9):
        self.channels = [FakeChannel() for _ in range(n_channels)]
        self.range = None

    def set_range(self, start, end):
        self.range = (start, end)

    def get_all_channels(self):
        return self.channels


class FakeTrack:
    def __init__(self, n_channels=9):
        self.sections = []
        self.n_channels = n_channels

    def add_section(self):
        sec = FakeSection(self.n_channels)
        self.sections.append(sec)
        return sec


class FakeBinding:
    def __init__(self, n_channels=9):
        self.tracks = []
        self.n_channels = n_channels

    def add_track(self, cls):
        track = FakeTrack(self.n_channels)
        self.tracks.append(track)
        return track


def _cam(rot=(0.0, 90.0, 0.0), loc=(0.0, -400.0, 170.0), movement="static",
         args=None):
    return {"loc": list(loc), "rot": list(rot), "fov": 52.0,
            "movement": movement, "movement_args": args or {}}


class BindCameraTest(unittest.TestCase):
    def test_contract_rot_order_to_unreal_keywords(self):
        actor = FakeCamera()
        cam = _cam(rot=(-9.8, -90.0, 2.0))
        with mock.patch.dict(sys.modules, {"unreal": FakeUnreal}):
            with mock.patch.object(_build, "_spawn_and_bind",
                                   side_effect=lambda seq, cls, configure:
                                   configure(actor) or "binding"):
                self.assertEqual(_bind_camera(None, cam), "binding")
        self.assertEqual((actor.rot.pitch, actor.rot.yaw, actor.rot.roll),
                         (-9.8, -90.0, 2.0))
        self.assertEqual((actor.loc.x, actor.loc.y, actor.loc.z),
                         (0.0, -400.0, 170.0))


class MovementKeysTest(unittest.TestCase):
    CAM = _cam(rot=(-9.8, -90.0, 0.0), loc=(0.0, 410.0, 170.0),
               movement="orbit", args={"orbit_radius": 260.0, "orbit_steps": 6})
    SHOT = {"cut_start": 0, "cut_end": 90, "shot_id": "S"}

    def test_orbit_aims_at_anchor_for_every_key(self):
        center = _orbit_center(self.CAM["loc"], self.CAM["rot"])
        self.assertAlmostEqual(center[0], 0.0, places=6)
        self.assertAlmostEqual(center[1], 0.0, places=6)
        self.assertAlmostEqual(center[2], 99.2, places=1)
        keys = _movement_keys(self.CAM, self.SHOT)
        self.assertEqual([k[0] for k in keys], [0, 15, 30, 45, 60, 75, 90])
        for _, loc, rot in keys:
            fwd = _camera_forward(rot)
            to = [center[i] - loc[i] for i in range(3)]
            dist = math.sqrt(sum(v * v for v in to))
            dot = sum(fwd[i] * to[i] for i in range(3)) / dist
            self.assertAlmostEqual(dot, 1.0, places=4)
            self.assertAlmostEqual(math.hypot(loc[0], loc[1]), 260.0, places=4)
        self.assertGreater(keys[3][1][1], 0.0)
        # _aim_rot 看向圆心：位置角 135° 的对侧朝向即 -45°
        self.assertAlmostEqual(keys[3][2][1], -45.0, places=4)

    def test_orbit_angular_speed_adaptive(self):
        # 017-C 修复：orbit 总角度按 30°/s 自适应，不再固定转 360°
        center = _orbit_center(self.CAM["loc"], self.CAM["rot"])
        keys = _movement_keys(self.CAM, self.SHOT, fps=30)
        a0 = math.atan2(keys[0][1][1] - center[1], keys[0][1][0] - center[0])
        a1 = math.atan2(keys[-1][1][1] - center[1], keys[-1][1][0] - center[0])
        deg_per_s = math.degrees(abs(a1 - a0)) / 3.0
        self.assertAlmostEqual(deg_per_s, 30.0, places=1)

    def test_orbit_total_degrees_override(self):
        cam = _cam(rot=(-9.8, -90.0, 0.0), loc=(0.0, 410.0, 170.0),
                   movement="orbit",
                   args={"orbit_radius": 260.0, "orbit_steps": 6,
                         "total_degrees": 45.0})
        center = _orbit_center(cam["loc"], cam["rot"])
        keys = _movement_keys(cam, self.SHOT, fps=30)
        a0 = math.atan2(keys[0][1][1] - center[1], keys[0][1][0] - center[0])
        a1 = math.atan2(keys[-1][1][1] - center[1], keys[-1][1][0] - center[0])
        self.assertAlmostEqual(math.degrees(abs(a1 - a0)), 45.0, places=1)

    def test_dolly_in_moves_toward_anchor(self):
        center = _orbit_center([708.7, 381.5, 278.9], [-12.6, -151.7, 0.0])
        cam = _cam(rot=(-12.6, -151.7, 0.0), loc=(708.7, 381.5, 278.9),
                   movement="dolly_in", args={"dolly_distance": 120.0})
        keys = _movement_keys(cam, self.SHOT)
        start = math.dist(keys[0][1], center)
        end = math.dist(keys[1][1], center)
        self.assertGreater(start, end)

    def test_static_and_unknown_have_no_keys(self):
        self.assertEqual(_movement_keys(_cam(), self.SHOT), [])
        self.assertEqual(_movement_keys(_cam(movement="pan_left"), self.SHOT), [])


class CameraMovementTrackTest(unittest.TestCase):
    SHOT = {"cut_start": 0, "cut_end": 90, "shot_id": "S"}

    def test_static_writes_one_key_at_cut_start(self):
        binding = FakeBinding()
        cam = _cam(rot=(-9.8, -90.0, 2.0), loc=(0.0, 410.0, 170.0),
                   movement="static")
        with mock.patch.dict(sys.modules, {"unreal": FakeUnreal}):
            _write_camera_movement(None, binding, cam, self.SHOT)
        sec = binding.tracks[0].sections[0]
        self.assertEqual(sec.range, (0, 90))
        values = [ch.keys for ch in sec.channels[:6]]
        self.assertEqual([v[0][1] for v in values],
                         [0.0, 410.0, 170.0, 2.0, -9.8, -90.0])
        self.assertTrue(all(len(v) == 1 for v in values), values)

    def test_unimplemented_movement_falls_back_to_static_key(self):
        binding = FakeBinding()
        cam = _cam(rot=(-9.8, -90.0, 0.0), loc=(0.0, 410.0, 170.0),
                   movement="pan_left")
        with mock.patch.dict(sys.modules, {"unreal": FakeUnreal}):
            _write_camera_movement(None, binding, cam, self.SHOT)
        self.assertEqual(len(binding.tracks), 1)
        self.assertEqual(len(binding.tracks[0].sections[0].channels[0].keys), 1)

    def test_short_channel_array_fails_loudly(self):
        binding = FakeBinding(n_channels=3)
        with mock.patch.dict(sys.modules, {"unreal": FakeUnreal}):
            with self.assertRaises(RuntimeError):
                _write_camera_movement(None, binding, _cam(), self.SHOT)


if __name__ == "__main__":
    unittest.main()

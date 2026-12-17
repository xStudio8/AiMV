# -*- coding: utf-8 -*-
"""017-C 互动 baked 预编译 mock 单测（不启动 UE）。"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MV = os.path.dirname(os.path.dirname(HERE))
if MV not in sys.path:
    sys.path.insert(0, MV)

from contract.interactions_baked import (
    compile_baked, door_angle_at)


def _open(frame=40, target="Door_01"):
    return {"frame": frame, "type": "trigger_event",
            "target": target, "action": "Open"}


class CompileBakedTest(unittest.TestCase):
    def test_open_door_curve(self):
        tracks, warnings = compile_baked([_open()], fps=30)
        self.assertEqual(warnings, [])
        self.assertEqual(len(tracks), 1)
        t = tracks[0]
        self.assertEqual(t["target"], "Door_01")
        self.assertEqual(t["kind"], "transform")
        self.assertEqual(t["property"], "rotation_yaw")
        self.assertEqual(t["keys"], [(40, 0.0), (70, 90.0)])

    def test_open_door_custom_duration_angle(self):
        it = _open()
        it["params"] = {"duration_seconds": 2.0, "angle": 45.0}
        tracks, _ = compile_baked([it], fps=30)
        self.assertEqual(tracks[0]["keys"], [(40, 0.0), (100, 45.0)])

    def test_door_angle_at_interpolation(self):
        tracks, _ = compile_baked([_open(frame=0)], fps=30)
        t = tracks[0]
        self.assertEqual(door_angle_at(t, 0), 0.0)
        self.assertEqual(door_angle_at(t, 15), 45.0)  # 0→90 线性中点（30 帧时长）
        self.assertEqual(door_angle_at(t, 30), 90.0)

    def test_deterministic_replay(self):
        it = [_open(), {"frame": 50, "type": "spawn_actor",
                        "target": "PRP_Badge"}]
        t1, w1 = compile_baked(it, fps=30)
        t2, w2 = compile_baked(it, fps=30)
        self.assertEqual(t1, t2)
        self.assertEqual(w1, w2)

    def test_physics_impulse_warns(self):
        it = {"frame": 70, "type": "physics_impulse", "target": "Rock_03",
              "impulse": [0, 0, 500]}
        tracks, warnings = compile_baked([it], fps=30)
        self.assertEqual(tracks, [])
        self.assertEqual(len(warnings), 1)
        self.assertIn("物理", warnings[0]["message"])

    def test_anim_notify_is_audit_only(self):
        it = {"frame": 45, "type": "anim_notify", "event": "SwingSword"}
        tracks, warnings = compile_baked([it], fps=30)
        self.assertEqual(tracks, [])
        self.assertEqual(warnings, [])

    def test_unknown_type_warns(self):
        it = {"frame": 10, "type": "teleport", "target": "X"}
        tracks, warnings = compile_baked([it], fps=30)
        self.assertEqual(tracks, [])
        self.assertTrue(any("未知" in w["message"] for w in warnings))


if __name__ == "__main__":
    unittest.main()

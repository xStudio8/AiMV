# -*- coding: utf-8 -*-
"""重复装配不得产生重复 spawnable 绑定或重复镜头轨。

模块功能：锁定装配计划的 binding_id 稳定且唯一，并用 merge_bindings()
证明重跑时对已有绑定做幂等合并而不是再次追加。
"""
import os
import sys
import unittest

_MV = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
if _MV not in sys.path:
    sys.path.insert(0, _MV)

from contract.handoff import HandoffModel  # noqa: E402
from ue.stages.assemble import merge_bindings  # noqa: E402
from ue.stages.registry import build_assembly_plan  # noqa: E402

SECTIONS = {
    "song": "rerun",
    "audio": "/Game/MV/Music/Rerun",
    "fps": 30,
    "sections": [
        {"id": "a", "start": 0, "end": 1, "cam": "MV_Cam_Wide"},
        {"id": "b", "start": 1, "end": 2, "cam": "MV_Cam_Close"},
        {"id": "c", "start": 2, "end": 3, "cam": "MV_Cam_Side"},
        {"id": "d", "start": 3, "end": 10, "cam": "MV_Cam_High"},
    ],
}


def _handoff():
    return HandoffModel(
        mesh_asset="/Game/Characters/Rerun/Rerun",
        mesh_fbx="D:/handoff/Rerun.fbx",
        skeleton_asset="/Game/Characters/Rerun/Skeleton_Rerun",
        skeleton_name="Skeleton_Rerun",
    )


def _plan():
    return build_assembly_plan("rerun", _handoff(), sections=SECTIONS)


class TestSpawnableRerun(unittest.TestCase):
    def test_binding_ids_are_stable_and_unique(self):
        first = _plan()
        second = _plan()
        ids_first = [b["binding_id"] for b in first["bindings"]]
        ids_second = [b["binding_id"] for b in second["bindings"]]
        self.assertEqual(len(ids_first), len(set(ids_first)))
        self.assertEqual(ids_first, ids_second)

    def test_camera_cuts_are_stable_and_non_overlapping(self):
        plan = _plan()
        first = plan["camera_cuts"]
        second = _plan()["camera_cuts"]
        self.assertEqual(first, second)
        self.assertEqual(plan["shot_plan_source"], "quarters")
        self.assertTrue(plan["shot_plan_note"])
        for left, right in zip(first, first[1:]):
            self.assertEqual(left["end_frame"], right["start_frame"])
        self.assertEqual(first[0]["start_frame"], 0)
        self.assertEqual(first[-1]["end_frame"], 300)

    def test_light_and_energy_activate_beat_plan(self):
        sections = {
            "song": "rerun",
            "audio": "/Game/MV/Music/Rerun",
            "fps": 30,
            "bpm": 120,
            "sections": [
                {"id": "Intro", "start": 0, "end": 1, "cam": "MV_Cam_Wide", "light": "cold"},
                {"id": "Verse1", "start": 1, "end": 5, "cam": "MV_Cam_Side", "energy": 3},
                {"id": "Chorus1", "start": 5, "end": 9, "cam": "MV_Cam_Close", "energy": 5},
                {"id": "Outro", "start": 9, "end": 10, "cam": "MV_Cam_Wide", "light": "cold"},
            ],
        }
        plan = build_assembly_plan("rerun", _handoff(), sections=sections)
        self.assertEqual(plan["shot_plan_source"], "beat")
        self.assertEqual(plan["shot_plan_note"], "")
        self.assertGreater(len(plan["camera_cuts"]), 4)
        self.assertEqual(plan["camera_cuts"][0]["start_frame"], 0)
        self.assertEqual(plan["camera_cuts"][-1]["end_frame"], 300)
        self.assertTrue(all("section_id" in c for c in plan["camera_cuts"]))
        for left, right in zip(plan["camera_cuts"], plan["camera_cuts"][1:]):
            self.assertEqual(left["end_frame"], right["start_frame"])

    def test_merge_bindings_is_idempotent(self):
        plan = _plan()
        existing = [dict(b) for b in plan["bindings"]]
        merged = merge_bindings(existing, plan["bindings"])
        self.assertEqual(len(merged), len(plan["bindings"]))
        self.assertEqual([b["binding_id"] for b in merged],
                         [b["binding_id"] for b in plan["bindings"]])


if __name__ == "__main__":
    unittest.main()

# -*- coding: utf-8 -*-
"""drama/produce.py 离线单测。"""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

_DRAMA = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                      "workflow", "drama")
if _DRAMA not in sys.path:
    sys.path.insert(0, _DRAMA)

import produce  # noqa: E402


def _write_plan(tmp):
    plan = {
        "schema": "drama-plan/v1", "episode": "EP01", "fps": 30,
        "total_frames": 60,
        "shots": [
            {"shot_id": "S1", "start_frame": 0, "end_frame": 60,
             "location": "茶馆", "characters": ["甲"], "dialogue": "你好",
             "camera": "CAM_A"},
        ],
    }
    path = os.path.join(tmp, "drama_plan.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(plan, fh)
    return path


class TestProduce(unittest.TestCase):
    def test_all_stages_written(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan_path = _write_plan(tmp)
            written = produce.produce(plan_path, tmp)
            for stage in ("d00_Plan", "d04_Perf", "d05_Voice", "d06_Set",
                          "d09_Render"):
                self.assertIn(stage, written)
                self.assertTrue(os.path.isfile(written[stage]))
            with open(written["d00_Plan"], "r", encoding="utf-8") as fh:
                task = json.load(fh)
            self.assertEqual(task["schema"], "drama-stage-task/v1")

    def test_lipsync_extra(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan_path = _write_plan(tmp)
            manifest_path = os.path.join(tmp, "lipsync.json")
            with open(manifest_path, "w", encoding="utf-8") as fh:
                json.dump({"schema": "lipsync-manifest/v1", "fps": 30,
                           "backend": "mock",
                           "jobs": [{"shot_id": "S1", "start_frame": 0,
                                     "end_frame": 60, "wav": "a.wav",
                                     "out_anim": "a.fbx"}]}, fh)
            written = produce.produce(plan_path, tmp, lipsync_path=manifest_path)
            self.assertIn("d05_Voice:lipsync", written)
            # 口型任务必须独立落盘，不得覆盖 plan 派生的 d05_Voice 对白视图
            self.assertEqual(
                os.path.basename(written["d05_Voice:lipsync"]),
                "d05_Voice_lipsync.json")
            self.assertTrue(os.path.isfile(written["d05_Voice"]))

    def test_missing_lipsync_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan_path = _write_plan(tmp)
            with self.assertRaises(produce.PlanLinkError):
                produce.produce(plan_path, tmp,
                                lipsync_path=os.path.join(tmp, "nope.json"))
            self.assertFalse(os.path.exists(os.path.join(tmp, "drama_tasks")))

    def test_lipsync_frames_must_match_plan(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan_path = _write_plan(tmp)
            manifest_path = os.path.join(tmp, "lipsync.json")
            with open(manifest_path, "w", encoding="utf-8") as fh:
                json.dump({"schema": "lipsync-manifest/v1", "fps": 30,
                           "backend": "mock",
                           "jobs": [{"shot_id": "S1", "start_frame": 0,
                                     "end_frame": 30, "wav": "a.wav",
                                     "out_anim": "a.fbx"}]}, fh)
            with self.assertRaises(produce.PlanLinkError):
                produce.produce(plan_path, tmp, lipsync_path=manifest_path)
            self.assertFalse(os.path.exists(os.path.join(tmp, "drama_tasks")))


class TestProduceCli(unittest.TestCase):
    def test_main_writes_tasks(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan_path = _write_plan(tmp)
            with mock.patch.object(
                    sys, "argv",
                    ["produce.py", "--plan", plan_path, "--out-dir", tmp]):
                self.assertEqual(produce.main(), 0)
            self.assertTrue(os.path.isfile(
                os.path.join(tmp, "drama_tasks", "d00_Plan.json")))


if __name__ == "__main__":
    unittest.main()

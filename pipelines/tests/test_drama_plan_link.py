# -*- coding: utf-8 -*-
"""drama/plan_link.py 离线单测：plan 裁剪、lipsync 转换、帧表对账、原子写。"""
import json
import os
import sys
import tempfile
import unittest

_DRAMA = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                      "workflow", "drama")
if _DRAMA not in sys.path:
    sys.path.insert(0, _DRAMA)
_MV = os.path.dirname(os.path.dirname(_DRAMA))
if _MV not in sys.path:
    sys.path.insert(0, _MV)

import plan_link  # noqa: E402
from contract.drama_sections import DramaScript, Shot  # noqa: E402


def _plan(**over):
    base = {
        "schema": "drama-plan/v1",
        "episode": "EP01",
        "fps": 30,
        "total_frames": 90,
        "shots": [
            {"shot_id": "S1", "start_frame": 0, "end_frame": 30,
             "location": "茶馆", "characters": ["甲"], "dialogue": "你好",
             "camera": "CAM_A"},
            {"shot_id": "S2", "start_frame": 30, "end_frame": 90,
             "location": "茶馆", "characters": ["甲", "乙"], "dialogue": "",
             "camera": "CAM_B"},
        ],
    }
    base.update(over)
    return base


class TestLoadPlan(unittest.TestCase):
    def test_ok(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "drama_plan.json")
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(_plan(), fh)
            plan = plan_link.load_plan(path)
            self.assertEqual(len(plan["shots"]), 2)

    def test_missing_file(self):
        with self.assertRaises(plan_link.PlanLinkError):
            plan_link.load_plan("X:/nope/drama_plan.json")

    def test_bad_schema(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "drama_plan.json")
            with open(path, "w", encoding="utf-8") as fh:
                json.dump({"schema": "other", "shots": []}, fh)
            with self.assertRaises(plan_link.PlanLinkError):
                plan_link.load_plan(path)
            with open(path, "w", encoding="utf-8") as fh:
                json.dump([], fh)
            with self.assertRaises(plan_link.PlanLinkError):
                plan_link.load_plan(path)

    def test_empty_shots(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "drama_plan.json")
            with open(path, "w", encoding="utf-8") as fh:
                json.dump({"schema": "drama-plan/v1", "shots": []}, fh)
            with self.assertRaises(plan_link.PlanLinkError):
                plan_link.load_plan(path)

    def test_bad_frames(self):
        bad = _plan()
        bad["shots"][1]["end_frame"] = 30
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "drama_plan.json")
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(bad, fh)
            with self.assertRaises(plan_link.PlanLinkError):
                plan_link.load_plan(path)

    def test_duplicate_shot_rejected(self):
        bad = _plan()
        bad["shots"].append(dict(bad["shots"][0]))
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "drama_plan.json")
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(bad, fh)
            with self.assertRaises(plan_link.PlanLinkError):
                plan_link.load_plan(path)

    def test_bad_fps_and_total_frames(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "drama_plan.json")
            for bad in (_plan(fps=30.0), _plan(total_frames=0),
                        _plan(total_frames=29)):
                with open(path, "w", encoding="utf-8") as fh:
                    json.dump(bad, fh)
                with self.assertRaises(plan_link.PlanLinkError):
                    plan_link.load_plan(path)


class TestStageTasks(unittest.TestCase):
    def test_perf_tasks(self):
        tasks = plan_link.stage_tasks(_plan(), "d04_Perf")
        self.assertEqual(tasks["schema"], "drama-stage-task/v1")
        self.assertEqual(tasks["stage"], "d04_Perf")
        shot = tasks["shots"][0]
        self.assertIn("characters", shot)
        self.assertNotIn("location", shot)

    def test_voice_tasks(self):
        tasks = plan_link.stage_tasks(_plan(), "d05_Voice")
        self.assertIn("dialogue", tasks["shots"][0])

    def test_unknown_stage(self):
        with self.assertRaises(plan_link.PlanLinkError):
            plan_link.stage_tasks(_plan(), "d99_Unknown")


class TestLipsyncJobs(unittest.TestCase):
    def test_ok(self):
        manifest = {
            "schema": "lipsync-manifest/v1", "fps": 30, "backend": "mock",
            "jobs": [{"shot_id": "S1", "start_frame": 0, "end_frame": 30,
                      "wav": "a.wav", "out_anim": "a.fbx"}],
        }
        jobs = plan_link.lipsync_jobs(manifest)
        self.assertEqual(jobs["shots"][0]["wav"], "a.wav")
        self.assertEqual(jobs["stage"], "d05_Voice")

    def test_bad_schema(self):
        with self.assertRaises(plan_link.PlanLinkError):
            plan_link.lipsync_jobs({"schema": "other"})
        with self.assertRaises(plan_link.PlanLinkError):
            plan_link.lipsync_jobs({
                "schema": "lipsync-manifest/v1",
                "jobs": [{"shot_id": "S1", "start_frame": 5, "end_frame": 5}],
            })

    def test_duplicate_shot_rejected(self):
        manifest = {
            "schema": "lipsync-manifest/v1", "fps": 30, "backend": "mock",
            "jobs": [
                {"shot_id": "S1", "start_frame": 0, "end_frame": 30},
                {"shot_id": "S1", "start_frame": 30, "end_frame": 60},
            ],
        }
        with self.assertRaises(plan_link.PlanLinkError):
            plan_link.lipsync_jobs(manifest)


class TestCrosscheck(unittest.TestCase):
    def test_consistent(self):
        plan = _plan()
        errors = plan_link.crosscheck(plan, {"shots": plan["shots"]})
        self.assertEqual(errors, [])

    def test_real_dump_has_frames(self):
        script = DramaScript(title="t", fps=24, shots=[
            Shot(shot_id="S1", duration_sec=1.0),
            Shot(shot_id="S2", duration_sec=2.0),
        ])
        data = script.to_dict()
        self.assertEqual([(s["start_frame"], s["end_frame"]) for s in data["shots"]],
                         [(0, 24), (24, 72)])
        plan = {"schema": "drama-plan/v1", "fps": 30, "total_frames": 90,
                "shots": [
                    {"shot_id": "S1", "start_frame": 0, "end_frame": 30},
                    {"shot_id": "S2", "start_frame": 30, "end_frame": 90},
                ]}
        self.assertEqual(plan_link.crosscheck(plan, data), [])

    def test_tolerance_allows_frame_drift(self):
        plan = _plan()
        sections = {"shots": [
            {"shot_id": "S1", "start_frame": 1, "end_frame": 30},
            {"shot_id": "S2", "start_frame": 30, "end_frame": 90},
        ]}
        self.assertTrue(plan_link.crosscheck(plan, sections))
        self.assertEqual(plan_link.crosscheck(plan, sections, tolerance=1), [])

    def test_frame_mismatch(self):
        plan = _plan()
        sections = {"shots": [{"shot_id": "S1", "start_frame": 5, "end_frame": 30}]}
        errors = plan_link.crosscheck(plan, sections)
        self.assertTrue(any("start_frame" in e for e in errors))

    def test_missing_shot(self):
        plan = _plan()
        sections = {"shots": [plan["shots"][0]]}
        errors = plan_link.crosscheck(plan, sections)
        self.assertTrue(any("S2" in e for e in errors))


class TestWriteTask(unittest.TestCase):
    def test_atomic_write(self):
        task = plan_link.stage_tasks(_plan(), "d00_Plan")
        with tempfile.TemporaryDirectory() as tmp:
            path = plan_link.write_task(task, tmp)
            self.assertEqual(os.path.basename(path), "d00_Plan.json")
            with open(path, "r", encoding="utf-8") as fh:
                back = json.load(fh)
            self.assertEqual(back["schema"], "drama-stage-task/v1")
            self.assertFalse(os.path.exists(path + ".tmp"))


if __name__ == "__main__":
    unittest.main()

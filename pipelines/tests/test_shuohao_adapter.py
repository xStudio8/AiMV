# -*- coding: utf-8 -*-
"""017 shuohao_adapter 字段归一 mock 单测（不启动 UE、不依赖 node）。"""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MV = os.path.dirname(os.path.dirname(HERE))
if MV not in sys.path:
    sys.path.insert(0, MV)

from workflow.drama.shuohao_adapter import (
    MOVEMENT_MAP, adapt_script, adapt_storyboard, build_episode)

_SCRIPT = {
    "source": "最后一班电梯",
    "episodes": [{
        "ep": 1, "hook": "捡到工牌", "cliff": "电梯咳嗽声",
        "scenes": [
            {"sceneId": "S01", "characters": ["C01"],
             "flow": [{"speaker": "C01", "line": "这卡三天前就锁值班室了。"}]},
            {"sceneId": "S02", "characters": ["C01"],
             "flow": [{"action": "电梯门自行打开"},
                      {"speaker": "VO", "line": "他没进去。"}]},
        ]}]}

_STORYBOARD = {
    "source": "最后一班电梯",
    "episodes": [{
        "ep": 1,
        "segments": [
            {"id": "E01-01", "sceneIndex": 1, "cuts": [
                {"beats": [1, 2], "seconds": 4, "size": "close",
                 "camera": "Push In", "characters": ["C01"]},
                {"beats": [3, 4], "seconds": 2, "size": "medium",
                 "camera": "Pan Right", "characters": ["C01"]},
            ]},
            {"id": "E01-02", "sceneIndex": 2, "cuts": [
                {"beats": [5, 6], "seconds": 3, "size": "wide",
                 "camera": "Static Shot", "characters": ["C01"]},
            ]},
        ]}]}


class AdaptScriptTest(unittest.TestCase):
    def test_scenes_pass_drama_front(self):
        from contract.drama_front import validate_script
        adapted = adapt_script(_SCRIPT)
        errors, _ = validate_script(adapted)
        self.assertEqual(errors, [])

    def test_vo_speaker_exempt(self):
        adapted = adapt_script(_SCRIPT)
        speakers = [d["speaker_id"] for s in adapted["scenes"]
                    for d in s["dialogues"]]
        self.assertIn("VO", speakers)

    def test_hook_cliff_derived(self):
        adapted = adapt_script(_SCRIPT)
        self.assertIn("捡到工牌", adapted["scenes"][0]["goal"])
        self.assertIn("咳嗽声", adapted["scenes"][-1]["turn"])


class AdaptStoryboardTest(unittest.TestCase):
    def test_movement_mapping(self):
        shots, warnings = adapt_storyboard(_STORYBOARD, fps=30)
        movements = [s["camera"]["movement"] for s in shots]
        self.assertEqual(movements, ["dolly_in", "pan_right", "static"])
        self.assertEqual(warnings, [])

    def test_cuts_contiguous(self):
        shots, _ = adapt_storyboard(_STORYBOARD, fps=30)
        self.assertEqual(shots[0]["cut_start"], 0)
        self.assertEqual(shots[1]["cut_start"], shots[0]["cut_end"])
        self.assertEqual(shots[2]["cut_start"], shots[1]["cut_end"])

    def test_unknown_camera_warns(self):
        sb = json.loads(json.dumps(_STORYBOARD))
        sb["episodes"][0]["segments"][0]["cuts"][0]["camera"] = "Crane Shot"
        shots, warnings = adapt_storyboard(sb, fps=30)
        self.assertEqual(shots[0]["camera"]["movement"], "static")
        self.assertEqual(len(warnings), 1)


class BuildEpisodeTest(unittest.TestCase):
    def test_episode_passes_schema_validation(self):
        from contract.episode_checks import validate_episode
        ep, errors = build_episode(_STORYBOARD, _SCRIPT, fps=30)
        self.assertEqual(errors, [])
        verr, _ = validate_episode(ep)
        self.assertEqual(verr, [])

    def test_episode_id_safe_for_chinese(self):
        ep, errors = build_episode(_STORYBOARD, _SCRIPT, fps=30)
        self.assertEqual(errors, [])
        self.assertRegex(ep["episode_id"], r"^[A-Za-z0-9_\-]+$")

    def test_contiguous_full_coverage(self):
        from contract.episode_checks import validate_episode
        ep, errors = build_episode(_STORYBOARD, _SCRIPT, fps=30)
        self.assertEqual(errors, [])
        cuts = [(s["cut_start"], s["cut_end"]) for s in ep["shots"]]
        for (s0, e0), (s1, _e1) in zip(cuts, cuts[1:]):
            self.assertEqual(e0, s1)  # 无空洞无重叠


if __name__ == "__main__":
    unittest.main()

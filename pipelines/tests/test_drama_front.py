# -*- coding: utf-8 -*-
"""017-A 前端创作链（rights/bible/script/shots）mock 单测（不启动 UE）。"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MV = os.path.dirname(os.path.dirname(HERE))
if MV not in sys.path:
    sys.path.insert(0, MV)

from contract.drama_front import (
    compile_shots,
    normalize_fingerprint,
    rights_gate,
    safe_episode_id,
    validate_bible,
    validate_rights,
    validate_script,
)


def _base_rights(**over):
    rights = {
        "source_name": "novel.txt",
        "source_hash": "a" * 64,
        "scope": {"adapt": True, "commercial": True},
        "status": "cleared",
    }
    rights.update(over)
    return rights


def _base_bible(**over):
    bible = {
        "title": "测试",
        "characters": [
            {"character_id": "zhou",
             "arc": {"desire": "安稳", "obstacle": "工牌", "price": "往事"}},
        ],
        "invariants": ["不变量%d" % i for i in range(5)],
    }
    bible.update(over)
    return bible


def _base_script(**over):
    script = {
        "title": "测试",
        "scenes": [
            {"scene_id": "S01", "slug": "INT. 电梯 - 夜",
             "goal": "巡楼", "conflict": "捡到工牌", "turn": "背面有字",
             "dialogues": [{"id": "D_001", "speaker_id": "zhou", "text": "谁？"}]},
        ],
    }
    script.update(over)
    return script


class RightsTest(unittest.TestCase):
    def test_valid(self):
        errors, warnings = validate_rights(_base_rights())
        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])

    def test_gate_blocked(self):
        self.assertEqual(rights_gate(_base_rights(status="blocked")), "blocked")

    def test_conditional_requires_remediation(self):
        errors, _ = validate_rights(_base_rights(status="conditional"))
        self.assertTrue(any("remediation" in e for e in errors))

    def test_voice_clone_requires_consent(self):
        errors, _ = validate_rights(_base_rights(voice_clone=True))
        self.assertTrue(any("书面授权" in e for e in errors))


class BibleTest(unittest.TestCase):
    def test_valid(self):
        errors, _ = validate_bible(_base_bible())
        self.assertEqual(errors, [])

    def test_arc_stage_missing(self):
        errors, _ = validate_bible(_base_bible(
            characters=[{"character_id": "zhou", "arc": {"desire": "x"}}]))
        self.assertTrue(any("弧光" in e for e in errors))

    def test_invariants_below_five(self):
        errors, _ = validate_bible(_base_bible(invariants=["只有一条"]))
        self.assertTrue(any("≥5" in e for e in errors))

    def test_duplicate_character_id(self):
        chars = [{"character_id": "zhou", "arc": {}},
                 {"character_id": "zhou", "arc": {}}]
        errors, _ = validate_bible(_base_bible(characters=chars))
        self.assertTrue(any("重复" in e for e in errors))


class ScriptTest(unittest.TestCase):
    def test_valid_with_bible(self):
        errors, _ = validate_script(_base_script(), bible=_base_bible())
        self.assertEqual(errors, [])

    def test_unknown_speaker_fails(self):
        script = _base_script()
        script["scenes"][0]["dialogues"] = [
            {"id": "D_001", "speaker_id": "ghost", "text": "…"}]
        errors, _ = validate_script(script, bible=_base_bible())
        self.assertTrue(any("不在 bible" in e for e in errors))

    def test_goal_conflict_turn_required(self):
        sc = _base_script()["scenes"][0]
        sc.pop("turn")
        errors, _ = validate_script(_base_script(scenes=[sc]))
        self.assertTrue(any("转折" in e for e in errors))


class CompileShotsTest(unittest.TestCase):
    def test_compile_and_schema_shape(self):
        ep, errors = compile_shots(_base_script())
        self.assertEqual(errors, [])
        self.assertEqual(len(ep["shots"]), 1)
        self.assertEqual(ep["shots"][0]["cut_start"], 0)
        self.assertEqual(ep["shots"][0]["cut_end"], 360)

    def test_contiguous_cuts_multi_scene(self):
        sc = _base_script()["scenes"][0]
        script = _base_script(shots=None, scenes=[sc, dict(sc, scene_id="S02")])
        ep, errors = compile_shots(script)
        self.assertEqual(errors, [])
        self.assertEqual(ep["shots"][1]["cut_start"], ep["shots"][0]["cut_end"])

    def test_safe_episode_id_for_chinese_title(self):
        ep, errors = compile_shots(_base_script(title="最后一班电梯"))
        self.assertEqual(errors, [])
        self.assertRegex(ep["episode_id"], r"^[A-Za-z0-9_\-]+$")

    def test_fingerprint_stable(self):
        ep1, _ = compile_shots(_base_script())
        ep2, _ = compile_shots(_base_script())
        self.assertEqual(normalize_fingerprint(ep1), normalize_fingerprint(ep2))


if __name__ == "__main__":
    unittest.main()

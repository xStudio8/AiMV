# -*- coding: utf-8 -*-
"""全局匹配策略契约测试：合法加载、严格校验、错误路径与字段可追溯。"""
import json
import os
import sys
import tempfile
import unittest

_MV = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
if _MV not in sys.path:
    sys.path.insert(0, _MV)

from contract.match_policy import MatchPolicyError, POLICY_PATH, load_policy  # noqa: E402


def _valid_policy():
    return {
        "schema": "mv-match-policy/v1",
        "weights": {"genre": 3, "mood": 2, "energy": 3, "section": 3},
        "hard_filters": {
            "vocal": ["female", "male"],
            "energy_min": 0.2,
            "play_rate_min": 0.85,
            "play_rate_max": 1.15,
        },
        "defaults": {
            "character": "/Game/C/Default",
            "stage_level": "/Game/S/Default",
            "light": "/Game/L/Default",
            "fx": "/Game/F/Default",
        },
        "rules": {
            "camera": {"pool": ["Wide"], "sections": {}},
            "fx": {"max_per_section": 2, "sections": {}},
            "light": {"energy_tiers": {}, "sections": {}},
        },
        "trace": True,
    }


def _write(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)


class TestMatchPolicy(unittest.TestCase):
    def test_repository_policy_loads(self):
        policy = load_policy()
        self.assertEqual(policy["schema"], "mv-match-policy/v1")
        self.assertEqual(set(policy["weights"]), {"genre", "mood", "energy", "section"})
        self.assertIsInstance(policy["trace"], bool)

    def test_custom_valid_policy_loads_and_preserves_values(self):
        data = _valid_policy()
        data["weights"]["genre"] = 7
        data["trace"] = False
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "match_policy.json")
            _write(path, data)
            policy = load_policy(path)
        self.assertEqual(policy["weights"]["genre"], 7)
        self.assertIs(policy["trace"], False)

    def test_missing_file_reports_expected_path(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "match_policy.json")
            with self.assertRaises(MatchPolicyError) as ctx:
                load_policy(path)
        self.assertIn(path, str(ctx.exception))
        self.assertIn("match_policy.json", str(ctx.exception))

    def test_invalid_json_reports_path(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "match_policy.json")
            with open(path, "w", encoding="utf-8") as f:
                f.write("{not json")
            with self.assertRaises(MatchPolicyError) as ctx:
                load_policy(path)
        self.assertIn(path, str(ctx.exception))

    def test_missing_field_reports_path_and_field(self):
        data = _valid_policy()
        del data["weights"]["section"]
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "match_policy.json")
            _write(path, data)
            with self.assertRaises(MatchPolicyError) as ctx:
                load_policy(path)
        msg = str(ctx.exception)
        self.assertIn(path, msg)
        self.assertIn("weights.section", msg)

    def test_type_error_reports_path_and_field(self):
        data = _valid_policy()
        data["weights"]["mood"] = "2"
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "match_policy.json")
            _write(path, data)
            with self.assertRaises(MatchPolicyError) as ctx:
                load_policy(path)
        msg = str(ctx.exception)
        self.assertIn(path, msg)
        self.assertIn("weights.mood", msg)

    def test_range_errors_are_explicit(self):
        cases = []
        low = _valid_policy()
        low["hard_filters"]["energy_min"] = 1.5
        cases.append(("hard_filters.energy_min", low))
        order = _valid_policy()
        order["hard_filters"]["play_rate_min"] = 1.3
        cases.append(("hard_filters.play_rate_max", order))
        rate = _valid_policy()
        rate["hard_filters"]["play_rate_max"] = 0
        cases.append(("hard_filters.play_rate_max", rate))
        for field_name, data in cases:
            with self.subTest(field=field_name):
                with tempfile.TemporaryDirectory() as td:
                    path = os.path.join(td, "match_policy.json")
                    _write(path, data)
                    with self.assertRaises(MatchPolicyError) as ctx:
                        load_policy(path)
                msg = str(ctx.exception)
                self.assertIn(path, msg)
                self.assertIn(field_name, msg)

    def test_defaults_must_be_nonempty_strings(self):
        data = _valid_policy()
        data["defaults"]["fx"] = ""
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "match_policy.json")
            _write(path, data)
            with self.assertRaises(MatchPolicyError) as ctx:
                load_policy(path)
        msg = str(ctx.exception)
        self.assertIn(path, msg)
        self.assertIn("defaults.fx", msg)

    def test_rules_and_trace_are_typed(self):
        data = _valid_policy()
        data["rules"]["camera"] = []
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "match_policy.json")
            _write(path, data)
            with self.assertRaises(MatchPolicyError) as ctx:
                load_policy(path)
        self.assertIn("rules.camera", str(ctx.exception))

        data = _valid_policy()
        data["trace"] = "yes"
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "match_policy.json")
            _write(path, data)
            with self.assertRaises(MatchPolicyError) as ctx:
                load_policy(path)
        self.assertIn("trace", str(ctx.exception))

    def test_no_hardcoded_weight_fallback_in_loader(self):
        with open(os.path.join(_MV, "contract", "match_policy.py"),
                  encoding="utf-8") as f:
            source = f.read()
        self.assertNotIn("DEFAULT_WEIGHTS", source)
        self.assertNotIn('"genre": 3', source)
        self.assertNotIn('"mood": 2', source)

    def test_actual_policy_path_is_global_config_root(self):
        self.assertEqual(os.path.basename(POLICY_PATH), "match_policy.json")
        self.assertEqual(os.path.basename(os.path.dirname(POLICY_PATH)), "config")


if __name__ == "__main__":
    unittest.main()

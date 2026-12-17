# -*- coding: utf-8 -*-
"""标准契约单测：配置加载、格式校验、源码比对与篡改拒绝。"""
import json
import os
import shutil
import tempfile
import unittest

from contract.standards import (NAMES, SCHEMA, StandardsError, check_all,
                                check_standard, load_standard, validate_standard)

MV = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))


class TestStandards(unittest.TestCase):
    def test_all_standards_load(self):
        for name in NAMES:
            with self.subTest(name=name):
                d = load_standard(name)
                self.assertEqual(validate_standard(d, name), [])

    def test_check_all_passes(self):
        results, problems = check_all(MV)
        self.assertEqual(problems, [])
        self.assertGreaterEqual(len(results), 40)
        bad = [r["id"] for r in results if not r["ok"]]
        self.assertEqual(bad, [])

    def test_bad_schema_rejected(self):
        d = load_standard("rig_standard")
        d["schema"] = "wrong"
        self.assertTrue(any("schema" in x for x in validate_standard(d, "rig_standard")))

    def test_tampered_expected_detected(self):
        td = tempfile.mkdtemp(prefix="mv_std_")
        try:
            for name in NAMES:
                shutil.copy(os.path.join(MV, "contract", "standards", name + ".json"), td)
            p = os.path.join(td, "blender_standard.json")
            with open(p, encoding="utf-8") as f:
                d = json.load(f)
            d["checks"][0]["equals"] = 999
            with open(p, "w", encoding="utf-8") as f:
                json.dump(d, f)
            results = check_standard("blender_standard", MV, td)
            self.assertFalse(results[0]["ok"])
            self.assertIn("expected", results[0]["detail"])
        finally:
            shutil.rmtree(td, ignore_errors=True)

    def test_missing_config_fails_closed(self):
        with self.assertRaises(StandardsError):
            load_standard("not_a_standard")


if __name__ == "__main__":
    unittest.main()

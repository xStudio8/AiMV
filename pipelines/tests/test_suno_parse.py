# -*- coding: utf-8 -*-
"""suno_parse 生产端默认能量与写盘前校验测试。"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

_MV = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _MV not in sys.path:
    sys.path.insert(0, _MV)

from workflow.s01_preprod import suno_parse  # noqa: E402


class SunoParseTests(unittest.TestCase):
    def test_default_energy_is_one_to_five(self):
        labels = ["Intro", "Verse", "PreChorus", "Chorus", "PostChorus",
                  "Bridge", "Interlude", "Breakdown", "Instrumental", "Outro"]
        items = [(label, i * 10, (i + 1) * 10) for i, label in enumerate(labels)]
        data = suno_parse.build_sections(items, audio="/Game/MV/Music/Test", bpm=120)
        self.assertEqual([s["energy"] for s in data["sections"]],
                         [1, 2, 3, 5, 4, 1, 3, 1, 3, 1])

    def test_invalid_rule_raises_before_write(self):
        rules = {"chorus": {"cam": "MV_Cam_Wide", "light": "warm",
                            "template": "wide", "energy": 9}}
        with self.assertRaises(ValueError) as ctx:
            suno_parse.build_sections(
                [("Chorus", 0, 10)], rules=rules,
                audio="/Game/MV/Music/Test", bpm=120)
        self.assertIn("energy must be", str(ctx.exception))

    def test_cli_invalid_rule_exits_without_output(self):
        with tempfile.TemporaryDirectory() as td:
            inp = os.path.join(td, "input.json")
            rules = os.path.join(td, "rules.json")
            out = os.path.join(td, "sections.json")
            with open(inp, "w", encoding="utf-8") as f:
                json.dump({"sections": [{"label": "Chorus", "start": 0, "end": 10}]}, f)
            with open(rules, "w", encoding="utf-8") as f:
                json.dump({"chorus": {"cam": "MV_Cam_Wide", "light": "warm",
                                      "template": "wide", "energy": 9}}, f)
            result = subprocess.run(
                [sys.executable, "-m", "workflow.s01_preprod.suno_parse",
                 inp, "--rules", rules, "--out", out,
                 "--audio", "/Game/MV/Music/Test", "--bpm", "120"],
                cwd=_MV, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("VALIDATE FAILED", result.stdout + result.stderr)
            self.assertFalse(os.path.exists(out))


if __name__ == "__main__":
    unittest.main()

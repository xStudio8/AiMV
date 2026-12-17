# -*- coding: utf-8 -*-
"""mv_library_contract 单测：加载 / 校验（python -m unittest 或 pytest 均可跑）。"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "contract"))

import mv_library_contract as contract  # noqa: E402

_CONTRACT_DIR = os.path.dirname(os.path.abspath(contract.__file__))
GOOD_LIB = os.path.join(_CONTRACT_DIR, "mv_library.csv")
GOOD_DICT = os.path.join(_CONTRACT_DIR, "mv_tag_dictionary.csv")


def write_csv(path, header, rows):
    import csv as _csv
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = _csv.DictWriter(fh, fieldnames=header)
        w.writeheader()
        for r in rows:
            w.writerow(r)


class TestLoad(unittest.TestCase):
    def test_load_tag_dictionary(self):
        d = contract.load_tag_dictionary(GOOD_DICT)
        self.assertIn("genre", d)
        self.assertIn("pop", d["genre"])
        self.assertEqual(d["energy"], {"1", "2", "3", "4", "5"})
        self.assertEqual(d["section"], {
            "Intro", "Verse", "PreChorus", "Chorus", "Bridge", "Drop", "Outro", "Instrumental"})

    def test_load_library_defaults(self):
        d = contract.load_tag_dictionary()
        rows = contract.load_library()
        self.assertEqual(contract.validate_library(rows, d), [])
        by_cat = {r["category"] for r in rows}
        self.assertEqual(by_cat, set(contract.CATEGORIES))
        dance = [r for r in rows if r["category"] == "dance"]
        for r in dance:
            self.assertIsInstance(r["native_bpm"], int)
            self.assertIsInstance(r["beats_length"], int)
            self.assertIsInstance(r["tags"]["energy"], int)


class TestValidate(unittest.TestCase):
    def setUp(self):
        self.tag_dict = contract.load_tag_dictionary(GOOD_DICT)
        self.row = {
            "asset_id": "T1", "category": "dance",
            "path": "/Game/Lib/Dance/A_Test", "tags": "genre:pop;energy:3",
            "native_bpm": "120", "beats_length": "32", "loopable": "True",
            "duration_sec": "64.0", "notes": "",
        }

    def test_unknown_tag(self):
        bad = dict(self.row, tags="genre:jazz")
        errors = contract.validate_library([bad], self.tag_dict)
        self.assertTrue(any("未知标签值" in e for e in errors), errors)

        unknown_dim = dict(self.row, tags="tempo:fast")
        errors = contract.validate_library([unknown_dim], self.tag_dict)
        self.assertTrue(any("未知标签维度" in e for e in errors), errors)

    def test_dance_required_fields(self):
        bad = dict(self.row, native_bpm="", beats_length=None)
        errors = contract.validate_library([bad], self.tag_dict)
        self.assertTrue(any("native_bpm" in e for e in errors), errors)
        self.assertTrue(any("beats_length" in e for e in errors), errors)

    def test_bad_category_and_path(self):
        errors = contract.validate_library([dict(self.row, category="song")], self.tag_dict)
        self.assertTrue(any("非法 category" in e for e in errors), errors)
        errors = contract.validate_library([dict(self.row, path="Content/Lib")], self.tag_dict)
        self.assertTrue(any("非法 path" in e for e in errors), errors)

    def test_ok_row(self):
        self.assertEqual(contract.validate_library([self.row], self.tag_dict), [])


if __name__ == "__main__":
    unittest.main()

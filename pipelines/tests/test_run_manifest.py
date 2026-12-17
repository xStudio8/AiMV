# -*- coding: utf-8 -*-
"""017-F handoff 指纹链（run_manifest）mock 单测：emit/篡改检测/replay。"""
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MV = os.path.dirname(os.path.dirname(HERE))
if MV not in sys.path:
    sys.path.insert(0, MV)

from contract.run_manifest import (
    emit, fingerprint, load_manifest, verify_chain)


class RunManifestTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.r1 = emit("rights", {"a": 1}, self.dir)
        self.r2 = emit("bible", {"b": 2}, self.dir, parent=self.r1)

    def test_fingerprint_stable_and_normalized(self):
        self.assertEqual(fingerprint({"a": 1, "status": "x"}),
                         fingerprint({"a": 1, "status": "y"}))

    def test_emit_chain_links_parent(self):
        rows = load_manifest(self.dir)
        self.assertEqual(rows[0]["parent_hash"], "")
        self.assertEqual(rows[1]["parent_hash"], rows[0]["hash"])
        self.assertEqual(rows[1]["hash8"], self.r2["hash8"])

    def test_ir_file_written_and_hashed(self):
        ir = os.path.join(self.dir, self.r1["ir_path"])
        with open(ir, encoding="utf-8") as f:
            obj = json.load(f)
        self.assertEqual(fingerprint(obj), self.r1["hash"])

    def test_verify_chain_passes(self):
        self.assertEqual(verify_chain(self.dir), [])

    def test_tampered_ir_detected(self):
        ir = os.path.join(self.dir, self.r1["ir_path"])
        with open(ir, "w", encoding="utf-8") as f:
            json.dump({"a": 999}, f)
        errors = verify_chain(self.dir)
        self.assertTrue(any("指纹不符" in e for e in errors))

    def test_missing_ir_detected(self):
        os.remove(os.path.join(self.dir, self.r1["ir_path"]))
        errors = verify_chain(self.dir)
        self.assertTrue(any("缺失" in e for e in errors))

    def test_verify_upto_stage(self):
        self.assertEqual(verify_chain(self.dir, upto_stage="rights"), [])


if __name__ == "__main__":
    unittest.main()

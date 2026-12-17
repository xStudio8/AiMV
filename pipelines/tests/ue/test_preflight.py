# -*- coding: utf-8 -*-
import json
import os
import sys
import tempfile
import unittest

_MV = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
if _MV not in sys.path:
    sys.path.insert(0, _MV)

from contract.handoff import MANIFEST_VERSION, HandoffModel  # noqa: E402
from ue.preflight import PreflightError, check_cache, check_handoff  # noqa: E402


def _good():
    return HandoffModel(mesh_asset="/Game/A/A", mesh_fbx="D:/a.fbx",
                        skeleton_asset="/Game/A/SK_A", skeleton_name="SK_A")


class TestCheckHandoff(unittest.TestCase):
    def test_good_handoff_passes(self):
        self.assertTrue(check_handoff(_good()))

    def test_empty_mesh_asset_raises(self):
        bad = HandoffModel(mesh_asset="", mesh_fbx="D:/a.fbx",
                           skeleton_asset=None, skeleton_name="")
        with self.assertRaises(PreflightError):
            check_handoff(bad)


class TestCheckCache(unittest.TestCase):
    def test_missing_doctor_report_fails_closed(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(PreflightError):
                check_cache(td)

    def test_skip_short_circuits(self):
        self.assertTrue(check_cache("D:/nope", skip=True))

    def test_invalid_doctor_report_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            log_dir = os.path.join(td, "Saved", "MV", "Log")
            os.makedirs(log_dir)
            with open(os.path.join(log_dir, "BlenderWorkflow_x.json"), "w",
                      encoding="utf-8") as f:
                json.dump({"schema": "bogus"}, f)
            with self.assertRaises(PreflightError):
                check_cache(td)


if __name__ == "__main__":
    unittest.main()

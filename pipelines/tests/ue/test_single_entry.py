# -*- coding: utf-8 -*-
"""UE 单一入口 fail-fast 测试（fake unreal）。

模块功能：锁定无 manifest 时立即失败，禁止回退 legacy。
"""
import os
import sys
import types
import unittest
from unittest import mock

_MV = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
if _MV not in sys.path:
    sys.path.insert(0, _MV)

if "unreal" not in sys.modules:
    _fake = types.ModuleType("unreal")
    _fake.EditorAssetLibrary = type("EditorAssetLibrary", (), {})
    _fake.log = lambda *a, **k: None
    sys.modules["unreal"] = _fake

from ue import pipeline  # noqa: E402


class TestSingleEntry(unittest.TestCase):
    def setUp(self):
        os.environ.pop("MV_HANDOFF", None)

    def test_no_manifest_fail_fast(self):
        with mock.patch.object(pipeline, "run_legacy",
                               side_effect=AssertionError("legacy must not run")):
            with self.assertRaises(SystemExit) as cm:
                pipeline.main([])
        self.assertIn("缺少 handoff manifest", str(cm.exception.code))

    def test_explicit_manifest_routes_to_handoff(self):
        with mock.patch.object(pipeline, "run_handoff", return_value=True) as run:
            self.assertEqual(pipeline.main(["--manifest", "h.json"]), 0)
        run.assert_called_once_with("h.json")


if __name__ == "__main__":
    unittest.main()

# -*- coding: utf-8 -*-
"""总门禁入口一致性：verify_mv_full.ps1 必须指向新单一入口与新报告。"""
import os
import unittest

_MV = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
_GATE = os.path.join(_MV, "verify_mv_full.ps1")


def _source():
    with open(_GATE, encoding="utf-8") as f:
        return f.read()


class TestVerifyMvFull(unittest.TestCase):
    def test_gate_points_to_single_entry(self):
        source = _source()
        self.assertIn("ue\\pipeline.py", source)
        self.assertIn("handoff_manifest.json", source)
        self.assertNotIn("Scripts\\MV\\mv_pipeline.py", source)
        self.assertNotIn("PIPELINE", source)

    def test_gate_consumes_new_report_and_preview_qa(self):
        source = _source()
        self.assertIn("mv-report/v1", source)
        self.assertIn("MVPipe_assemble.json", source)
        self.assertIn("preview_qa.json", source)
        self.assertIn("verify_render_frames.py", source)

    def test_gate_treats_unknown_as_failure(self):
        source = _source().upper()
        self.assertIn("UNKNOWN", source)
        self.assertIn("FAIL", source)

    def test_gate_supports_explicit_report_date(self):
        source = _source()
        self.assertIn("MV_REPORT_DATE", source)
        self.assertIn("ReportDate", source)
        self.assertNotIn(
            "$LOG_DIR = Join-Path $ROOT \"Saved\\MV\\Log\\$(Get-Date -Format 'yyyyMMdd')\"",
            source)


if __name__ == "__main__":
    unittest.main()

# -*- coding: utf-8 -*-
"""报告 verdict 与像素验收一致性：任何 FAIL/UNKNOWN/不完整都禁止整段渲染。"""
import os
import sys
import tempfile
import unittest

_MV = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
if _MV not in sys.path:
    sys.path.insert(0, _MV)

from workflow.s11_render.verify_render_frames import render_gate_decision  # noqa: E402
from ue import report as mv_report  # noqa: E402


def _report(verdict, **overrides):
    data = {
        "schema": "mv-report/v1",
        "schema_version": 1,
        "verdict": verdict,
        "run_complete": True,
        "full_coverage": True,
        "counts": {"PASS": 1},
        "generator": "test",
        "generated": "2026-11-30 00:00:00",
        "generated_epoch": 1.0,
        "run_id": "test",
        "sources": [],
        "payload": {},
        "payload_sha256": "x",
    }
    data.update(overrides)
    return data


def _qa(verdict):
    return {"verdict": verdict, "problems": [], "frames": []}


class TestReportVerdict(unittest.TestCase):
    def test_pass_report_and_pass_pixel_qa_allows_full(self):
        decision = render_gate_decision(_report("PASS"), _qa("PASS"))
        self.assertTrue(decision["allowed"], decision["problems"])

    def test_unknown_or_incomplete_report_blocks_full(self):
        for report, label in (
                (_report("UNKNOWN"), "verdict"),
                (_report("PASS", run_complete=False), "run_complete"),
                (_report("PASS", full_coverage=False), "full_coverage"),
                (_report("PASS", schema="old"), "schema")):
            with self.subTest(label=label):
                self.assertFalse(
                    render_gate_decision(report, _qa("PASS"))["allowed"])

    def test_failed_pixel_qa_blocks_full_even_with_pass_report(self):
        decision = render_gate_decision(_report("PASS"), _qa("FAIL"))
        self.assertFalse(decision["allowed"])
        self.assertTrue(any("像素" in p for p in decision["problems"]))

    def test_unknown_step_result_never_emits_pass_report(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "unknown.json")
            data = mv_report.emit_step_results(
                path, [{"name": "render", "status": "UNKNOWN"}],
                generator="test")
            self.assertEqual(data["verdict"], mv_report.VERDICT_UNKNOWN)
            self.assertFalse(data["run_complete"])
            problems = mv_report.verify_report(path)
            self.assertTrue(any("UNKNOWN" in p for p in problems), problems)


if __name__ == "__main__":
    unittest.main()

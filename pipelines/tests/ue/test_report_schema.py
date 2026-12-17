# -*- coding: utf-8 -*-
import os
import sys
import tempfile
import unittest

_MV = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
if _MV not in sys.path:
    sys.path.insert(0, _MV)

from ue import log, report  # noqa: E402

_PROJ = os.path.dirname(os.path.dirname(_MV))


class TestReportSchema(unittest.TestCase):
    def test_schema_constants_are_locked(self):
        self.assertEqual(report.REPORT_SCHEMA, "mv-report/v1")
        self.assertEqual(report.SCHEMA_VERSION, 1)

    def test_write_then_verify_passes(self):
        with tempfile.TemporaryDirectory() as td:
            out = os.path.join(td, "r.json")
            report.write_report(out, {"a": 1}, generator="t",
                                verdict=report.VERDICT_PASS)
            self.assertEqual(report.verify_report(out), [])

    def test_tampered_payload_is_rejected(self):
        import json
        with tempfile.TemporaryDirectory() as td:
            out = os.path.join(td, "r.json")
            report.write_report(out, {"a": 1}, generator="t",
                                verdict=report.VERDICT_PASS)
            with open(out, encoding="utf-8") as f:
                data = json.load(f)
            data["payload"]["a"] = 2
            with open(out, "w", encoding="utf-8") as f:
                json.dump(data, f)
            self.assertNotEqual(report.verify_report(out), [])


class TestLogRoot(unittest.TestCase):
    def test_log_root_is_project_saved(self):
        self.assertEqual(os.path.normcase(log.log_root()),
                         os.path.normcase(os.path.join(_PROJ, "Saved", "MV", "Log")))


if __name__ == "__main__":
    unittest.main()

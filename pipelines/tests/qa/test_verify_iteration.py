# -*- coding: utf-8 -*-
"""qa/verify_iteration.py（Spec-Kit 迭代审计）单测：全部用 tempfile 临时目录构造 fixture。

契约：.specify/specs/005-iteration-audit/contracts/iteration-audit.md
schema：mv-iteration-audit/v1
规范命令下运行：python -m unittest discover -s Scripts/MV/tests -t Scripts/MV
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

_MV = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))  # Scripts/MV
if _MV not in sys.path:
    sys.path.insert(0, _MV)

TOOL = os.path.join(_MV, "pipelines", "qa", "verify_iteration.py")


class VerifyIterationBase(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="iteraudit_")
        self.report_path = os.path.join(self.root, "iteration_audit.json")

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def _write(self, rel, text):
        path = os.path.join(self.root, *rel.split("/"))
        parent = os.path.dirname(path)
        if parent and not os.path.isdir(parent):
            os.makedirs(parent)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path

    def _feature(self, name, status="Draft", plan=False, tasks=None, evidence=0):
        base = ".specify/specs/%s" % name
        self._write("%s/spec.md" % base, "# Feature: %s\n\n**Status**: %s\n" % (name, status))
        if plan:
            self._write("%s/plan.md" % base, "# Plan\n")
        if tasks is not None:
            self._write("%s/tasks.md" % base, tasks)
        for i in range(evidence):
            self._write("%s/evidence/final_%d.md" % (base, i), "# evidence\n")
        return base

    def _completed(self, name, tasks="- [x] T001 done\n", evidence=1):
        return self._feature(name, status="Completed (2026-12-02)", plan=True,
                             tasks=tasks, evidence=evidence)

    def _run(self):
        return subprocess.run(
            [sys.executable, TOOL, "--root", self.root, "--report", self.report_path],
            capture_output=True, text=True, encoding="utf-8",
        )

    def _report(self):
        with open(self.report_path, encoding="utf-8") as f:
            return json.load(f)

    def _codes(self, rep):
        return [f["code"] for f in rep["findings"]]


class VerifyIterationPass(VerifyIterationBase):
    def test_valid_tree_passes_and_lists_active_candidate(self):
        self._completed("001-done")
        self._feature("002-next")
        self._write(".specify/feature.json",
                    json.dumps({"feature_directory": ".specify/specs/001-done"}))
        p = self._run()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        rep = self._report()
        self.assertEqual(rep["schema"], "mv-iteration-audit/v1")
        self.assertEqual(rep["verdict"], "PASS")
        self.assertEqual(rep["counts"], {"features": 2, "completed": 1, "active": 1, "findings": 0})
        self.assertEqual([c["id"] for c in rep["candidates"]], ["002"])
        self.assertEqual(rep["findings"], [])

    def test_missing_feature_pointer_passes(self):
        self._completed("001-done")
        p = self._run()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(self._report()["verdict"], "PASS")

    def test_active_feature_may_lack_plan_tasks_evidence(self):
        self._feature("001-active")
        p = self._run()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        rep = self._report()
        self.assertEqual(rep["candidates"][0]["id"], "001")
        self.assertEqual(rep["findings"], [])


class VerifyIterationFail(VerifyIterationBase):
    def test_duplicate_feature_number_fails(self):
        self._feature("001-a")
        self._feature("001-b")
        p = self._run()
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("duplicate_feature_number", self._codes(self._report()))

    def test_completed_with_unchecked_task_fails(self):
        self._completed("001-done", tasks="- [x] T001 done\n- [ ] T002 not done\n")
        p = self._run()
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        rep = self._report()
        self.assertIn("unchecked_tasks", self._codes(rep))
        self.assertEqual(rep["features"][0]["unchecked_tasks"], 1)

    def test_completed_with_empty_evidence_fails(self):
        base = self._completed("001-done", evidence=0)
        os.makedirs(os.path.join(self.root, *base.split("/"), "evidence"))
        p = self._run()
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("missing_evidence", self._codes(self._report()))

    def test_dangling_feature_pointer_fails(self):
        self._completed("001-done")
        self._write(".specify/feature.json",
                    json.dumps({"feature_directory": ".specify/specs/099-missing"}))
        p = self._run()
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("dangling_feature_pointer", self._codes(self._report()))

    def test_pointer_outside_specs_fails(self):
        self._completed("001-done")
        self._write(".specify/feature.json",
                    json.dumps({"feature_directory": "Scripts/MV"}))
        p = self._run()
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("feature_pointer_outside_specs", self._codes(self._report()))

    def test_missing_specs_root_fails(self):
        p = self._run()
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("missing_specs_root", self._codes(self._report()))

    def test_invalid_feature_dir_fails(self):
        self._write(".specify/specs/not-numbered/spec.md", "**Status**: Draft\n")
        p = self._run()
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("invalid_feature_dir", self._codes(self._report()))


if __name__ == "__main__":
    unittest.main()

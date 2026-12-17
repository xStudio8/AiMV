# -*- coding: utf-8 -*-
"""qa/verify_docs.py（文档审计）单测：全部用 tempfile 临时目录构造 fixture。

契约：.specify/specs/002-optimize-mv-pipeline/contracts/doc-audit.md
data-model：DocAuditReport（schema/verdict/broken/divergent/identical/exempted）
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

TOOL = os.path.join(_MV, "pipelines", "qa", "verify_docs.py")


class VerifyDocsBase(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="docaudit_")
        self.report_path = os.path.join(self.root, "audit.json")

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

    def _run(self, root=None):
        root = root or self.root
        return subprocess.run(
            [sys.executable, TOOL, "--root", root, "--report", self.report_path],
            capture_output=True, text=True, encoding="utf-8",
        )

    def _report(self):
        with open(self.report_path, encoding="utf-8") as f:
            return json.load(f)


class VerifyDocsExtraction(VerifyDocsBase):
    def test_broken_backtick_ref_reported_with_line(self):
        self._write("AGENTS.md", "见 `Scripts/foo.py` 的说明。\n")
        p = self._run()
        self.assertEqual(p.returncode, 1)
        rep = self._report()
        self.assertEqual(rep["schema"], "mv-doc-audit/v1")
        self.assertEqual(rep["verdict"], "FAIL")
        self.assertEqual(len(rep["broken"]), 1)
        self.assertEqual(rep["broken"][0]["file"], "AGENTS.md")
        self.assertEqual(rep["broken"][0]["line"], 1)
        self.assertTrue(rep["broken"][0]["path"].endswith("foo.py"))

    def test_existing_ref_passes(self):
        self._write("AGENTS.md", "运行 `Scripts/tool.py`。\n")
        self._write("Scripts/tool.py", "# stub\n")
        p = self._run()
        self.assertEqual(p.returncode, 0)
        rep = self._report()
        self.assertEqual(rep["verdict"], "PASS")
        self.assertEqual(rep["broken"], [])

    def test_python_command_in_fence_extracted(self):
        self._write("AGENTS.md", "```bash\npython Scripts/missing_tool.py --x\n```\n")
        p = self._run()
        self.assertEqual(p.returncode, 1)
        paths = [b["path"] for b in self._report()["broken"]]
        self.assertTrue(any(x.replace("\\", "/").endswith("missing_tool.py") for x in paths), paths)

    def test_powershell_file_command_extracted(self):
        self._write("AGENTS.md", "```powershell\npowershell -File Scripts\\gate.ps1\n```\n")
        p = self._run()
        self.assertEqual(p.returncode, 1)
        paths = [b["path"] for b in self._report()["broken"]]
        self.assertTrue(any(x.replace("\\", "/").endswith("gate.ps1") for x in paths), paths)

    def test_python_flag_first_arg_not_extracted(self):
        self._write("AGENTS.md", "```bash\npython -m unittest discover -s Scripts/MV/tests -t Scripts/MV\n```\n")
        p = self._run()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(self._report()["broken"], [])


class VerifyDocsExemption(VerifyDocsBase):
    def test_template_placeholder_exempt(self):
        self._write("AGENTS.md", "模板路径 `config/<song_id>/sections.json`。\n")
        p = self._run()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        rep = self._report()
        self.assertEqual(rep["broken"], [])
        self.assertTrue(any(e["reason"] == "template_placeholder" for e in rep["exempted"]))

    def test_virtual_path_and_url_exempt(self):
        self._write("AGENTS.md", "`/Game/Animations/GASP/Animations` 与 `https://docs.example.com/a.md`\n")
        p = self._run()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        reasons = {e["reason"] for e in self._report()["exempted"]}
        self.assertIn("ue_virtual_path", reasons)
        self.assertIn("url", reasons)

    def test_bareword_without_separator_skipped(self):
        self._write("AGENTS.md", "见 `README.md` 与 `sections.json`。\n")
        p = self._run()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(self._report()["broken"], [])

    def test_brace_expansion_exempt(self):
        self._write("AGENTS.md", "见 `workflow/s08_light/{build,steps}.py`。\n")
        p = self._run()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertTrue(any(e["reason"] == "brace_expansion" for e in self._report()["exempted"]))

    def test_command_fragment_exempt(self):
        self._write("AGENTS.md", "参数 `-script=D:/Project/VirtualStudio/Scripts/MV/x.py` 见说明。\n")
        p = self._run()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertTrue(any(e["reason"] == "command_fragment" for e in self._report()["exempted"]))

    def test_saved_runtime_artifact_exempt(self):
        self._write("AGENTS.md", "绑定记录 `Saved/MV/bind_rainbow.json`。\n")
        p = self._run()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertTrue(any(e["reason"] == "runtime_artifact" for e in self._report()["exempted"]))


class VerifyDocsScoping(VerifyDocsBase):
    def test_out_of_scope_roots_not_scanned(self):
        self._write("AGENTS.md", "干净。\n")
        self._write("Assets/x.md", "断链 `Scripts/nope.py`\n")
        self._write("Other.md", "根目录非 AGENTS 的 md 不在扫描范围 `Scripts/nope2.py`\n")
        p = self._run()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(self._report()["broken"], [])

    def test_nonexistent_root_usage_error(self):
        p = self._run(root=os.path.join(self.root, "does_not_exist"))
        self.assertEqual(p.returncode, 2)


class VerifyDocsDuplicates(VerifyDocsBase):
    def test_divergent_same_name_not_fail(self):
        self._write("AGENTS.md", "干净。\n")
        self._write("Scripts/a/G.md", "v1\n")
        self._write("Scripts/b/G.md", "v2\n")
        p = self._run()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        rep = self._report()
        self.assertEqual(rep["verdict"], "PASS")
        self.assertEqual(len(rep["divergent"]), 1)
        self.assertEqual(rep["divergent"][0]["name"], "G.md")

    def test_identical_same_name_listed_not_fail(self):
        self._write("AGENTS.md", "干净。\n")
        self._write("Scripts/a/H.md", "same\n")
        self._write("Scripts/b/H.md", "same\n")
        p = self._run()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        rep = self._report()
        self.assertEqual(rep["verdict"], "PASS")
        self.assertEqual(len(rep["identical"]), 1)
        self.assertEqual(rep["identical"][0]["name"], "H.md")


class VerifyDocsArchives(VerifyDocsBase):
    def test_archive_zones_not_scanned(self):
        self._write("AGENTS.md", "干净。\n")
        self._write("Scripts/Docs/x.md", "断链 `Scripts/nope.py`\n")
        self._write("Saved/MV/_Bak/b/c.md", "断链 `Scripts/nope2.py`\n")
        self._write("Scripts/MV/legacy/z.md", "断链 `Scripts/nope3.py`\n")
        p = self._run()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(self._report()["broken"], [])

    def test_windows_copy_suffix_duplicate_detected(self):
        self._write("AGENTS.md", "干净。\n")
        self._write("Scripts/a/MV_RENDER_WORKFLOW.md", "v1\n")
        self._write("Scripts/a/MV_RENDER_WORKFLOW (2).md", "v2\n")
        p = self._run()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        rep = self._report()
        self.assertEqual(len(rep["divergent"]), 1)
        self.assertEqual(rep["divergent"][0]["name"], "MV_RENDER_WORKFLOW.md")
        self.assertTrue(any(x.endswith(" (2).md") for x in (rep["divergent"][0]["a"], rep["divergent"][0]["b"])))

    def test_doc_relative_resolution(self):
        self._write("AGENTS.md", "干净。\n")
        self._write("Scripts/MV/README.md", "入口 `ue/pipeline.py`。\n")
        self._write("Scripts/MV/ue/pipeline.py", "# stub\n")
        p = self._run()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(self._report()["broken"], [])

    def test_scripts_mv_base_resolution(self):
        self._write("AGENTS.md", "干净。\n")
        self._write("Scripts/MV/workflow/s11/README.md", "渲染 `ue/render_mv.py`。\n")
        self._write("Scripts/MV/ue/render_mv.py", "# stub\n")
        p = self._run()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(self._report()["broken"], [])

    def test_file_skip_marker(self):
        self._write("AGENTS.md", "干净。\n")
        self._write("Scripts/ledger.md", "<!-- doc-audit:skip -->\n历史台账 `Scripts/gone.py`\n")
        p = self._run()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        rep = self._report()
        self.assertEqual(rep["broken"], [])
        self.assertIn("Scripts/ledger.md", rep["skipped_files"])

    def test_conventional_per_dir_names_not_duplicates(self):
        self._write("AGENTS.md", "干净。\n")
        self._write("Scripts/a/README.md", "a\n")
        self._write("Scripts/b/README.md", "b\n")
        self._write("Scripts/a/AGENTS.md", "a\n")
        self._write("Scripts/b/AGENTS.md", "b\n")
        p = self._run()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        rep = self._report()
        self.assertEqual(rep["divergent"], [])
        self.assertEqual(rep["identical"], [])


if __name__ == "__main__":
    unittest.main()

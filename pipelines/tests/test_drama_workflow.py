# -*- coding: utf-8 -*-
"""短剧工作流离线单测：registry 三视图 / runner 步骤解析 / cli payload。

不 import bpy、不启动 Blender（runner 的 blender 子进程路径由缺文件早退覆盖）。
"""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

_DRAMA = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                      "workflow", "drama")
if _DRAMA not in sys.path:
    sys.path.insert(0, _DRAMA)

import registry  # noqa: E402
import runner  # noqa: E402


class TestRegistry(unittest.TestCase):
    def test_validate_no_root(self):
        self.assertTrue(registry.validate_registry())

    def test_validate_with_root(self):
        self.assertTrue(registry.validate_registry(_DRAMA))

    def test_payload_shape(self):
        payload = registry.registry_payload()
        self.assertEqual(len(payload["workflow_stages"]), 12)
        self.assertEqual(len(payload["checkpoint_steps"]), 8)
        self.assertEqual(len(payload["matrix_stages"]), 6)
        self.assertIn("d00_Plan", [r[0] for r in payload["workflow_stages"]])

    def test_checkpoint_dirs_covered(self):
        for num, _name, stage_dir, _label in registry.CHECKPOINT_STEPS:
            self.assertEqual(registry.CHECKPOINT_STAGE_DIRS[num], stage_dir)


class TestRunnerResolve(unittest.TestCase):
    def test_all(self):
        self.assertEqual(runner.resolve_steps("all"), [str(i).zfill(2) for i in range(1, 9)])

    def test_numbers(self):
        self.assertEqual(runner.resolve_steps("1,4"), ["01", "04"])

    def test_names(self):
        self.assertEqual(runner.resolve_steps("spec,voice"), ["01", "04"])

    def test_legacy_numbered_name(self):
        self.assertEqual(runner.resolve_steps("01_spec"), ["01"])

    def test_unknown_step(self):
        with self.assertRaises(ValueError):
            runner.resolve_steps("nope")

    def test_step_paths_needs_single(self):
        with self.assertRaises(ValueError):
            runner.step_paths("1,2", "check")


class TestStepPaths(unittest.TestCase):
    def test_script_location(self):
        _blend, script = runner.step_paths("04", "check", root=_DRAMA)
        self.assertEqual(
            os.path.basename(script), "voice_check.py")
        self.assertTrue(script.replace("\\", "/").endswith("d05_Voice/voice_check.py"))

    def test_master_fallback(self):
        blend, _script = runner.step_paths("01", "check", root=_DRAMA)
        self.assertTrue(blend.replace("\\", "/").endswith("drama_master.blend"))

    def test_file_override(self):
        blend, _script = runner.step_paths("01", "check", root=_DRAMA,
                                           file="X:/tmp/neg.blend")
        self.assertEqual(blend, "X:/tmp/neg.blend")


class TestExecuteStepsMissingBlend(unittest.TestCase):
    def test_missing_blend_fails_fast_without_blender(self):
        # file= 指向不存在的副本：应在调起 blender 前早退（缺检查点文件）
        payload, code = runner.execute_steps(
            "01", "check", root=_DRAMA,
            file="X:/drama_neg_never_exists.blend",
            blender="blender-never-installed.exe")
        self.assertEqual(payload["failed"], 1)
        self.assertEqual(code, 1)
        self.assertEqual(payload["results"][0]["verdict"], "FAIL")


class TestExecuteStepsBadBlender(unittest.TestCase):
    def test_bad_blender_reports_fail_without_raising(self):
        with tempfile.TemporaryDirectory() as tmp:
            blend = os.path.join(tmp, "drama_master.blend")
            with open(blend, "wb") as handle:
                handle.write(b"")
            payload, code = runner.execute_steps(
                "01", "check", root=_DRAMA, file=blend,
                blender="blender-never-installed.exe", log_dir_path=tmp)
        self.assertEqual(code, 1)
        self.assertEqual(payload["results"][0]["verdict"], "FAIL")
        self.assertIn("启动失败", payload["results"][0]["reason"])


class TestCli(unittest.TestCase):
    def test_registry_ok(self):
        import cli
        rc = cli.main(["registry"])
        self.assertEqual(rc, 0)

    def test_registry_json_payload(self):
        import cli
        payload = json.loads(json.dumps(registry.registry_payload()))
        self.assertIn("checkpoint_steps", payload)

    def test_doctor_bad_blender_reports_fail(self):
        import cli
        with mock.patch.object(runner, "find_blender",
                               return_value="blender-never-installed.exe"), \
                mock.patch("subprocess.run", side_effect=OSError("boom")):
            self.assertEqual(cli.main(["doctor"]), 1)


if __name__ == "__main__":
    unittest.main()

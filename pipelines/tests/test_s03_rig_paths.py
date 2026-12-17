# -*- coding: utf-8 -*-
"""s03_rig 路径可移植性与 S2 可核验回归（纯 Python，不 import unreal/bpy）。"""
import ast
import importlib
import importlib.util
import os
import sys
import tempfile
import types
import unittest
from unittest import mock

_MV = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_S03 = os.path.join(_MV, "workflow", "s03_rig")
_PROJECT = os.path.dirname(os.path.dirname(_MV))
if _MV not in sys.path:
    sys.path.insert(0, _MV)


def _source(name):
    path = os.path.join(_S03, name)
    with open(path, encoding="utf-8") as f:
        return f.read()


def _tree(name):
    return ast.parse(_source(name), filename=name)


def _load(name, modname):
    path = os.path.join(_S03, name)
    spec = importlib.util.spec_from_file_location(modname, path)
    if spec is None or spec.loader is None:
        raise ImportError("无法加载 %s" % path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _under(path, root):
    p = os.path.abspath(path)
    r = os.path.abspath(root)
    return p == r or p.startswith(r + os.sep)


def _literals(name):
    return [
        n.value for n in ast.walk(_tree(name))
        if isinstance(n, ast.Constant) and isinstance(n.value, str)
    ]


def _asset_file(content_root, game_path):
    rel = game_path.replace("/Game/", "", 1).replace("/", os.sep)
    path = os.path.join(content_root, rel + ".uasset")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(b"")
    return path


class TestS03PathDefaults(unittest.TestCase):
    def test_rig_library_defaults_under_project_assets(self):
        mod = _load("rig_library_setup.py", "s03_rig_library_defaults")
        assets = os.path.join(_PROJECT, "Assets")
        self.assertTrue(_under(mod.DEFAULT_ZIP, assets), mod.DEFAULT_ZIP)
        self.assertTrue(_under(mod.DEFAULT_OUT, assets), mod.DEFAULT_OUT)
        self.assertTrue(mod.DEFAULT_ZIP.endswith(
            os.path.join("AutoRigPro", "Auto-Rig Pro Rig Library.zip")))
        self.assertTrue(mod.DEFAULT_OUT.endswith(
            os.path.join("pro", "lib", "rig_library")))

    def test_rig_library_has_no_absolute_project_literals(self):
        bad = [v for v in _literals("rig_library_setup.py")
               if v.startswith(r"D:\Project\VirtualStudio") or v.startswith(r"D:\Assets")]
        self.assertFalse(bad, "默认值不得再硬编码绝对路径: %r" % bad)

    def test_mv_02_defaults_and_missing_dir(self):
        src = _source("mv_02_rig_standard.py")
        self.assertIn('if __name__ == "__main__":', src)
        fake_bpy = types.ModuleType("bpy")
        with mock.patch.dict(sys.modules, {"bpy": fake_bpy}):
            mod = _load("mv_02_rig_standard.py", "s03_mv_02_defaults")
        assets = os.path.join(_PROJECT, "Assets")
        self.assertTrue(_under(mod.RIG_DIR, assets), mod.RIG_DIR)
        self.assertTrue(_under(mod.ANIM_DIR, assets), mod.ANIM_DIR)
        self.assertTrue(_under(mod.REPORT, os.path.join(_PROJECT, "Saved", "MV")),
                        mod.REPORT)
        self.assertIn("s03_rig", mod.REPORT)
        with tempfile.TemporaryDirectory() as tmp:
            setattr(mod, "RIG_DIR", os.path.join(tmp, "missing"))
            setattr(mod, "REPORT", os.path.join(tmp, "audit.json"))
            self.assertEqual(mod.main(), 1)
            self.assertFalse(os.path.exists(mod.REPORT))

    def test_setup_standard_rig_has_main_guard(self):
        src = _source("setup_standard_rig.py")
        self.assertIn('if __name__ == "__main__":', src)
        fake_unreal = types.ModuleType("unreal")
        with mock.patch.dict(sys.modules, {"unreal": fake_unreal}):
            mod = _load("setup_standard_rig.py", "s03_setup_guard")
        self.assertTrue(callable(mod.main))


class TestS03StaticConstraints(unittest.TestCase):
    def test_steps_uses_contract_content_and_no_exec(self):
        src = _source("steps.py")
        self.assertIn("from contract.paths import CONTENT", src)
        self.assertNotIn("exec(", src)
        self.assertNotIn('os.path.join(os.path.dirname(os.path.dirname(_SETUP)), "Content")', src)

    def test_steps_correct_calls_main_then_validate(self):
        src = _source("steps.py")
        self.assertIn("setup_standard_rig.main()", src)
        correct = src.split("def correct", 1)[1].split("def fix", 1)[0]
        self.assertIn("return validate(c)", correct)
        self.assertIn("except Exception", correct)

    def test_mv_02_uses_contract_paths(self):
        src = _source("mv_02_rig_standard.py")
        self.assertIn("from contract.paths import ASSETS, SAVED_MV", src)
        self.assertIn('os.path.join(ASSETS, "mv", "workflow", "02_Rig")', src)
        self.assertIn('os.path.join(SAVED_MV, "Log"', src)
        self.assertNotIn(r"D:\Assets\mv\pro", src)
        self.assertNotIn(r"D:\Project\VirtualStudio", src)


class TestS2Correct(unittest.TestCase):
    def _load_steps(self):
        fake_ue = types.ModuleType("unreal")
        holder = {"content": ""}
        setattr(fake_ue, "EditorAssetLibrary", types.SimpleNamespace(
            does_asset_exist=lambda p: os.path.isfile(
                os.path.join(holder["content"],
                             p.replace("/Game/", "", 1).replace("/", os.sep) + ".uasset"))))
        fake_setup = types.ModuleType("workflow.s03_rig.setup_standard_rig")
        setattr(fake_setup, "main", lambda: None)
        with mock.patch.dict(sys.modules, {
                "unreal": fake_ue,
                "workflow.s03_rig.setup_standard_rig": fake_setup}):
            steps = _load("steps.py", "s03_steps_correct")
            core = importlib.import_module("ue.stages.core")
        return steps, fake_ue, fake_setup, holder, core

    def _run(self, steps, fake_ue, fake_setup, core, build):
        with mock.patch.dict(sys.modules, {
                "unreal": fake_ue,
                "workflow.s03_rig.setup_standard_rig": fake_setup}):
            setattr(fake_setup, "main", build)
            with mock.patch.object(
                    importlib.import_module("workflow.s03_rig"),
                    "setup_standard_rig", fake_setup, create=True):
                return core.STEPS["S2"]({}, "correct")

    def test_correct_passes_only_after_assets_exist(self):
        steps, fake_ue, fake_setup, holder, core = self._load_steps()
        with tempfile.TemporaryDirectory() as tmp:
            setattr(steps, "CONTENT", tmp)
            holder["content"] = tmp

            def build():
                _asset_file(tmp, steps.STD_SKELETON)
                _asset_file(tmp, steps.STD_MESH)

            verdict, payload = self._run(steps, fake_ue, fake_setup, core, build)
            self.assertEqual(verdict, "PASS", payload)
            self.assertTrue(payload.get("in_ue"))

    def test_correct_fails_when_main_builds_nothing(self):
        steps, fake_ue, fake_setup, holder, core = self._load_steps()
        with tempfile.TemporaryDirectory() as tmp:
            setattr(steps, "CONTENT", tmp)
            holder["content"] = tmp
            verdict, payload = self._run(steps, fake_ue, fake_setup, core, lambda: None)
            self.assertEqual(verdict, "FAIL", payload)
            self.assertEqual(sorted(payload.get("missing", [])),
                             sorted([steps.STD_SKELETON, steps.STD_MESH]))

    def test_correct_fails_when_main_raises(self):
        steps, fake_ue, fake_setup, holder, core = self._load_steps()
        with tempfile.TemporaryDirectory() as tmp:
            setattr(steps, "CONTENT", tmp)
            holder["content"] = tmp

            def boom():
                raise RuntimeError("boom")

            verdict, payload = self._run(steps, fake_ue, fake_setup, core, boom)
            self.assertEqual(verdict, "FAIL", payload)
            self.assertIn("boom", payload.get("error", ""))

    def test_correct_fails_without_ue(self):
        steps, fake_ue, fake_setup, holder, core = self._load_steps()
        with tempfile.TemporaryDirectory() as tmp:
            setattr(steps, "CONTENT", tmp)
            holder["content"] = tmp
            with mock.patch.dict(sys.modules, {"unreal": None}):
                verdict, payload = core.STEPS["S2"]({}, "correct")
            self.assertEqual(verdict, "FAIL", payload)
            self.assertIn("UE", payload.get("error", ""))


if __name__ == "__main__":
    unittest.main()

# -*- coding: utf-8 -*-
"""s04_anim 路径可移植性、序列解析与入口副作用回归（纯 Python）。"""
import importlib.util
import os
import sys
import types
import unittest
from unittest import mock

_MV = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_S04 = os.path.join(_MV, "workflow", "s04_anim")
_PROJECT = os.path.dirname(os.path.dirname(_MV))
if _MV not in sys.path:
    sys.path.insert(0, _MV)


def _source(name):
    with open(os.path.join(_S04, name), encoding="utf-8") as f:
        return f.read()


def _load(name, modname):
    path = os.path.join(_S04, name)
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


def _active_sources():
    """s04 现役 .py；debug / retarget_debug 为历史探针，不参与本契约。"""
    for root, dirs, files in os.walk(_S04):
        dirs[:] = [d for d in dirs if d not in ("debug", "retarget_debug", "__pycache__")]
        for name in sorted(files):
            if name.endswith(".py"):
                path = os.path.join(root, name)
                with open(path, encoding="utf-8") as f:
                    yield path, f.read()


def _load_steps():
    fake_ue = types.ModuleType("unreal")
    fake_core = types.ModuleType("workflow._runner.core")
    setattr(fake_core, "step", lambda *a, **k: (lambda f: f))
    fake_helpers = types.ModuleType("workflow._runner.ue_helpers")

    class Holder:
        def __init__(self, **kw):
            self.__dict__.update(kw)

        def __getitem__(self, key):
            return getattr(self, key)

        def get(self, key, default=None):
            return getattr(self, key, default)

    setattr(fake_helpers, "CHAR_DIR", "/Game/Characters/BlenderMV")
    setattr(fake_helpers, "_Holder", Holder)
    setattr(fake_helpers, "_asset_pkg", lambda a: None)
    setattr(fake_helpers, "_char_comps", lambda c: [])
    setattr(fake_helpers, "_seq_anim_tracks", lambda seq: [])
    fake_report = types.ModuleType("ue.report")
    setattr(fake_report, "VERDICT_PASS", "PASS")
    setattr(fake_report, "VERDICT_FAIL", "FAIL")
    with mock.patch.dict(sys.modules, {
            "unreal": fake_ue,
            "workflow._runner.core": fake_core,
            "workflow._runner.ue_helpers": fake_helpers,
            "ue.report": fake_report}):
        return _load("steps.py", "s04_steps_sequence")


class TestSequenceResolution(unittest.TestCase):
    def test_config_seq_wins_and_is_reported(self):
        steps = _load_steps()
        path, src = steps._seq_default({"args": {"song": "rainbow"}})
        self.assertEqual(path, "/Game/MV/Sequences/彩虹节拍/MV_Master_Fritia")
        self.assertEqual(src["source"], "config:rainbow/anim_seq.json")

    def test_env_used_when_config_has_no_seq(self):
        steps = _load_steps()
        with mock.patch.dict(os.environ, {"MV_SEQ": "/Game/MV/Sequences/Test/MV_Test"}):
            path, src = steps._seq_default({"args": {"song": "qiannian_zhilian"}})
        self.assertEqual(path, "/Game/MV/Sequences/Test/MV_Test")
        self.assertEqual(src["source"], "env:MV_SEQ")

    def test_missing_seq_is_none_not_another_song(self):
        steps = _load_steps()
        with mock.patch.dict(os.environ, {"MV_SEQ": ""}):
            path, src = steps._seq_default({"args": {"song": "qiannian_zhilian"}})
        self.assertIsNone(path)
        self.assertEqual(src["source"], "missing")
        self.assertNotIn("最初的声音", str(path))


class TestS04StaticConstraints(unittest.TestCase):
    def test_no_machine_paths_in_active_sources(self):
        bad = []
        for path, src in _active_sources():
            if r"D:\Project\VirtualStudio" in src or r"D:/Unreal" in src or r"D:\Assets" in src:
                bad.append(os.path.basename(path))
        self.assertFalse(bad, "s04 现役脚本不得写死本机盘符: %r" % bad)

    def test_steps_has_no_fake_defaults_or_root_motion_claim(self):
        src = _source("steps.py")
        self.assertNotIn("_SEQ_FALLBACK", src)
        self.assertNotIn("SourMiku", src)
        self.assertNotIn('CHAR_DIR + "/初音/Animations"', src)
        self.assertNotIn("根位移", src)

    def test_steps_resolves_args_then_config_then_env(self):
        src = _source("steps.py")
        self.assertIn('c["args"].get("seq")', src)
        self.assertIn("_seq_default(c)", src)
        self.assertIn("VERDICT_FAIL", src)

    def test_importers_use_contract_paths_and_overrides(self):
        gasp = _source("import_gasp_animations.py")
        morro = _source("import_morro_motion.py")
        self.assertIn("from contract.paths import ASSETS", gasp)
        self.assertIn("GASP_SRC_ROOT", gasp)
        self.assertIn("from contract.paths import CONTENT", morro)
        self.assertIn("MORRO_SRC_DIR", morro)

    def test_importers_fail_loud_on_empty_source(self):
        gasp = _source("import_gasp_animations.py")
        morro = _source("import_morro_motion.py")
        self.assertIn("os.path.isdir(SRC_ROOT)", gasp)
        self.assertIn("SystemExit(1)", gasp)
        self.assertIn("os.path.isdir(SRC_DIR)", morro)
        self.assertIn("if not fbx_files", morro)
        self.assertIn("SystemExit(1)", morro)

    def test_mv03_uses_project_paths_and_cli(self):
        src = _source("mv_03_anim_standard.py")
        self.assertIn("from contract.paths import ASSETS, SAVED_MV", src)
        self.assertIn("--anim-dir", src)
        self.assertIn("--motion", src)
        self.assertIn("--out-dir", src)
        self.assertIn('os.path.join(SAVED_MV, "Log"', src)
        self.assertIn("os.makedirs(", src)
        self.assertIn('if __name__ == "__main__":', src)

    def test_bind_and_verify_have_main_guards(self):
        for name in ("bind_all_chars.py", "verify_char_bind.py"):
            src = _source(name)
            self.assertIn('if __name__ == "__main__":', src, name)
            self.assertNotIn("\nREPORT =", src, name)
            self.assertNotIn("\nOUT =", src, name)

    def test_metahuman_report_goes_to_saved_mv(self):
        src = _source(os.path.join("retarget", "retarget_gasp_to_metahuman.py"))
        self.assertIn(
            'report_path("retarget_gasp_to_metahuman.out", stage="s04_anim")', src)
        self.assertNotIn(
            'os.path.join(os.path.dirname(os.path.abspath(__file__)),\n'
            '                             "retarget_gasp_to_metahuman.out")', src)


class TestMv03Defaults(unittest.TestCase):
    def test_default_paths_are_project_relative(self):
        fake_bpy = types.ModuleType("bpy")
        with mock.patch.dict(sys.modules, {"bpy": fake_bpy}):
            mod = _load("mv_03_anim_standard.py", "s04_mv03_defaults")
        assets = os.path.join(_PROJECT, "Assets")
        self.assertTrue(_under(mod.ANIM_DIR, assets), mod.ANIM_DIR)
        self.assertTrue(_under(mod.MOTION, assets), mod.MOTION)
        self.assertTrue(_under(mod.OUT_DIR, os.path.join(_PROJECT, "Saved", "MV")),
                        mod.OUT_DIR)
        self.assertIn("s04_anim", mod.OUT_DIR)


if __name__ == "__main__":
    unittest.main()

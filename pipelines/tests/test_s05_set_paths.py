# -*- coding: utf-8 -*-
"""s05_set 路径、失败语义、UI 基线与入口副作用回归（纯 Python）。"""
import importlib.util
import os
import sys
import tempfile
import types
import unittest
from unittest import mock

_MV = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_S05 = os.path.join(_MV, "workflow", "s05_set")
_PROJECT = os.path.dirname(os.path.dirname(_MV))
if _MV not in sys.path:
    sys.path.insert(0, _MV)


def _source(name):
    with open(os.path.join(_S05, name), encoding="utf-8") as f:
        return f.read()


def _load(name, modname, bpy=None, mathutils=None):
    path = os.path.join(_S05, name)
    spec = importlib.util.spec_from_file_location(modname, path)
    if spec is None or spec.loader is None:
        raise ImportError("无法加载 %s" % path)
    module = importlib.util.module_from_spec(spec)
    patches = {}
    if bpy is not None:
        patches["bpy"] = bpy
    if mathutils is not None:
        patches["mathutils"] = mathutils
    with mock.patch.dict(sys.modules, patches):
        spec.loader.exec_module(module)
    return module


def _fake_bpy():
    return types.ModuleType("bpy")


def _fake_mathutils():
    class _Quat:
        pass

    class _Euler:
        def __init__(self, *args, **kwargs):
            pass

        def to_quaternion(self):
            return _Quat()

    mod = types.ModuleType("mathutils")
    mod.Euler = _Euler
    return mod


def _fake_ui_bpy():
    cam = types.SimpleNamespace(name="MV_Cam")
    body = types.SimpleNamespace(name="Body", visible_get=lambda: True)
    face = types.SimpleNamespace(name="Face", visible_get=lambda: True)
    objs = {"Body": body, "Face": face,
            "A": types.SimpleNamespace(name="A"),
            "B": types.SimpleNamespace(name="B"),
            "C": types.SimpleNamespace(name="C"),
            "D": types.SimpleNamespace(name="D")}
    sc = types.SimpleNamespace(
        frame_current=123, camera=cam, name="Scene", objects=[],
        as_pointer=lambda: 1)
    rl = types.SimpleNamespace(type="R_LAYERS", scene=sc)
    ng = types.SimpleNamespace(name="NG", library=None, nodes=[rl])
    sc.compositing_node_group = ng

    region = types.SimpleNamespace(view_perspective="PERSP",
                                   view_distance=8.0)
    shading = types.SimpleNamespace(type="SOLID", color_type="TEXTURE")
    overlay = types.SimpleNamespace(show_overlays=True)
    space = types.SimpleNamespace(region_3d=region, shading=shading,
                                  overlay=overlay)
    area = types.SimpleNamespace(
        type="VIEW_3D", spaces=types.SimpleNamespace(active=space))
    screen = types.SimpleNamespace(name="Layout", areas=[area])
    bpy = types.ModuleType("bpy")
    bpy.data = types.SimpleNamespace(
        objects=objs, libraries=[], screens=[screen],
        filepath="dummy.blend", workspaces={})
    bpy.context = types.SimpleNamespace(
        scene=sc, view_layer=types.SimpleNamespace(objects=[1] * 6),
        window=None)
    bpy.path = types.SimpleNamespace(abspath=lambda p: p)
    return bpy


def _under(path, root):
    p = os.path.abspath(path)
    r = os.path.abspath(root)
    return p == r or p.startswith(r + os.sep)


class TestS05Paths(unittest.TestCase):
    def test_no_machine_paths_in_active_sources(self):
        bad = []
        for fn in os.listdir(_S05):
            if not fn.endswith(".py"):
                continue
            src = _source(fn)
            if (r"D:\Project\VirtualStudio" in src or r"D:/Unreal" in src
                    or r"D:\Assets" in src):
                bad.append(fn)
        self.assertFalse(bad, "s05 现役脚本不得写死本机盘符: %r" % bad)

    def test_mv04_defaults_are_project_relative(self):
        fake = _fake_bpy()
        with mock.patch.dict(os.environ, {
                "MV_S05_LIB_ENV": "", "MV_S05_OUT_DIR": ""}):
            mod = _load("mv_04_set_standard.py", "s05_mv04_defaults",
                        bpy=fake)
        assets = os.path.join(_PROJECT, "Assets")
        self.assertTrue(_under(mod.LIB_ENV, assets), mod.LIB_ENV)
        self.assertTrue(_under(mod.OUT_DIR,
                               os.path.join(_PROJECT, "Saved", "MV")),
                        mod.OUT_DIR)
        self.assertIn("s05_set", mod.OUT_DIR)

    def test_mv04_env_overrides(self):
        lib = os.path.join(tempfile.gettempdir(), "s05_lib")
        out = os.path.join(tempfile.gettempdir(), "s05_out")
        fake = _fake_bpy()
        with mock.patch.dict(os.environ, {
                "MV_S05_LIB_ENV": lib, "MV_S05_OUT_DIR": out}):
            mod = _load("mv_04_set_standard.py", "s05_mv04_env",
                        bpy=fake)
        self.assertEqual(mod.LIB_ENV, lib)
        self.assertEqual(mod.OUT_DIR, out)

    def test_enforce_defaults_and_override(self):
        fake = _fake_bpy()
        with mock.patch.dict(os.environ, {"MV_S05_WF_ROOT": ""}):
            mod = _load("enforce_collections.py", "s05_enforce_defaults",
                        bpy=fake)
        self.assertTrue(_under(
            mod.WF, os.path.join(_PROJECT, "Assets", "mv", "workflow")),
            mod.WF)
        with mock.patch.dict(os.environ, {
                "MV_S05_WF_ROOT": r"D:\tmp\wf"}):
            mod = _load("enforce_collections.py", "s05_enforce_env",
                        bpy=fake)
        self.assertEqual(mod.WF, r"D:\tmp\wf")


class TestS05FailLoud(unittest.TestCase):
    def test_mv04_missing_input_is_nonzero_and_no_registry(self):
        fake = _fake_bpy()
        with mock.patch.dict(os.environ, {
                "MV_S05_LIB_ENV": "", "MV_S05_OUT_DIR": ""}):
            mod = _load("mv_04_set_standard.py", "s05_mv04_empty",
                        bpy=fake)
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "out")
            self.assertEqual(
                mod.main(["--lib-env", os.path.join(tmp, "missing"),
                          "--out-dir", out]), 1)
            self.assertFalse(os.path.exists(
                os.path.join(out, "set_modules.json")))

    def test_enforce_all_skipped_is_nonzero(self):
        fake = _fake_bpy()
        with mock.patch.dict(os.environ, {
                "MV_S05_WF_ROOT": "", "MV_S05_OUT_DIR": ""}):
            mod = _load("enforce_collections.py", "s05_enforce_skip",
                        bpy=fake)
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(mod.main(["--root", tmp]), 1)

    def test_enforce_missing_root_is_nonzero(self):
        mod = _load("enforce_collections.py", "s05_enforce_missing",
                    bpy=_fake_bpy())
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(
                mod.main(["--root", os.path.join(tmp, "missing")]), 1)

    def test_dcc_build_single_shot_failure_is_nonzero(self):
        mod = _load("dcc_build.py", "s05_dcc_build_fail",
                    bpy=_fake_bpy(), mathutils=_fake_mathutils())
        mod._load_plan = lambda: {"shots": [{"shot_id": "S1"},
                                            {"shot_id": "S2"}]}
        mod.build_shot = lambda shot, i: i == 0
        self.assertEqual(mod.main([]), 1)
        self.assertEqual(mod.main(["--shot", "1"]), 1)

    def test_dcc_build_plan_missing_and_bad_index(self):
        mod = _load("dcc_build.py", "s05_dcc_build_plan",
                    bpy=_fake_bpy(), mathutils=_fake_mathutils())
        with tempfile.TemporaryDirectory() as tmp:
            mod.core.BD = os.path.join(tmp, "missing.json")
            self.assertEqual(mod.main([]), 1)
        mod._load_plan = lambda: {"shots": [{"shot_id": "S1"}]}
        self.assertEqual(mod.main(["--shot", "9"]), 1)
        self.assertEqual(mod.main(["--shot"]), 1)

    def test_dcc_layout_single_shot_failure_is_nonzero(self):
        mod = _load("dcc_layout.py", "s05_dcc_layout_fail",
                    bpy=_fake_bpy())
        mod._load_plan = lambda: {"shots": [{"shot_id": "S1"},
                                            {"shot_id": "S2"}]}
        mod.layout_shot = lambda shot: shot["shot_id"] == "S1"
        self.assertEqual(mod.main([]), 1)


class TestS05UIBaseline(unittest.TestCase):
    def _ui(self, modname="s05_ui"):
        return _load("master_ui_guard.py", modname,
                     bpy=_fake_ui_bpy(), mathutils=_fake_mathutils())

    def test_structure_checks_pass_without_exact_baseline(self):
        mod = self._ui("s05_ui_structure")
        r = mod.checks()
        self.assertTrue(all(ok for _, ok, _ in r), r)
        names = [n for n, _, _ in r]
        self.assertFalse(any("对象总数" in n for n in names))
        self.assertFalse(any("当前帧" in n for n in names))
        self.assertEqual(mod.main(["--check"]), 0)

    def test_explicit_baseline_mismatch_is_nonzero(self):
        mod = self._ui("s05_ui_baseline")
        self.assertEqual(mod.main(["--check", "--expected-objects", "999",
                                   "--expected-frame", "999"]), 1)

    def test_fix_rechecks_and_returns_final_verdict(self):
        mod = self._ui("s05_ui_fix")
        called = []
        mod.fix = lambda: called.append(True)
        mod.checks = mock.Mock(side_effect=[
            [("x", False, "")], [("x", False, "")]])
        self.assertEqual(mod.main(["--fix"]), 1)
        self.assertEqual(len(called), 1)
        self.assertEqual(mod.checks.call_count, 2)

    def test_unknown_argument_is_nonzero(self):
        mod = self._ui("s05_ui_unknown")
        with self.assertRaises(SystemExit) as cm:
            mod.main(["--nope"])
        self.assertNotEqual(cm.exception.code, 0)


class TestS05EntryAndDocs(unittest.TestCase):
    def test_main_guards(self):
        for name in ("mv_04_set_standard.py", "enforce_collections.py",
                     "master_ui_guard.py", "dcc_build.py", "dcc_layout.py"):
            self.assertIn('if __name__ == "__main__":', _source(name), name)

    def test_dcc_build_has_no_stage_import_or_duplicate_main(self):
        src = _source("dcc_build.py")
        self.assertNotIn("s08_light", src)
        self.assertNotIn("three_point_light", src)
        self.assertIn("from dcc_blender.lighting import", src)
        self.assertEqual(src.count("def main("), 1)
        self.assertNotIn("main_loop", src)

    def test_build_has_no_stale_map_constants(self):
        src = _source("build.py")
        self.assertNotIn("SRC_MAP", src)
        self.assertNotIn("DST_MAP", src)

    def test_ui_no_hardcoded_baseline(self):
        src = _source("master_ui_guard.py")
        self.assertNotIn("CHECK_MODE", src)
        self.assertNotIn("对象总数 72", src)
        self.assertNotIn("当前帧 958", src)
        self.assertIn("--expected-objects", src)
        self.assertIn("--expected-frame", src)

    def test_docs_match_real_modules(self):
        agents = _source("AGENTS.md")
        readme = _source("README.md")
        self.assertNotIn("set_dresser.py", agents)
        for name in ("steps.py", "build.py", "dcc_build.py", "dcc_layout.py",
                     "mv_04_set_standard.py", "enforce_collections.py",
                     "master_ui_guard.py"):
            self.assertIn(name, agents, name)
        for token in ("MV_S05_LIB_ENV", "MV_S05_WF_ROOT",
                      "--expected-objects", "Saved/MV"):
            self.assertIn(token, readme, token)


if __name__ == "__main__":
    unittest.main()

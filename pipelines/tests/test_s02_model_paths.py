# -*- coding: utf-8 -*-
"""s02_model 路径可移植性回归（纯 Python，不 import unreal/bpy）。"""
import ast
import importlib
import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

_MV = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_S02 = os.path.join(_MV, "workflow", "s02_model")
_PROJECT = os.path.dirname(os.path.dirname(_MV))


def _source(relpath):
    path = os.path.join(_S02, relpath)
    with open(path, encoding="utf-8") as f:
        return f.read()


def _tree(relpath):
    return ast.parse(_source(relpath), filename=relpath)


def _load(relpath, name):
    path = os.path.join(_S02, relpath)
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError("无法加载 %s" % path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _under(path, root):
    p = os.path.abspath(path)
    r = os.path.abspath(root)
    return p == r or p.startswith(r + os.sep)


class TestContractPaths(unittest.TestCase):
    def test_exposes_project_assets_and_uproject(self):
        paths = importlib.import_module("contract.paths")
        self.assertTrue(hasattr(paths, "ASSETS"), "contract.paths 必须暴露 ASSETS")
        self.assertTrue(hasattr(paths, "UE_CMD"), "contract.paths 必须暴露 UE_CMD")
        self.assertTrue(hasattr(paths, "UPROJECT"), "contract.paths 必须暴露 UPROJECT")
        self.assertEqual(paths.ASSETS, os.path.join(paths.PROJECT, "Assets"))
        self.assertEqual(paths.UPROJECT,
                         os.path.join(paths.PROJECT, "VirtualStudio.uproject"))
        self.assertTrue(paths.UE_CMD)

    def test_ue_cmd_env_override(self):
        env = os.environ.copy()
        env["MV_UE_CMD"] = r"C:\tmp\CustomUnrealEditor-Cmd.exe"
        code = "import contract.paths as p; print(p.UE_CMD)"
        r = subprocess.run([sys.executable, "-c", code], cwd=_MV, env=env,
                           capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), env["MV_UE_CMD"])

    def test_empty_ue_cmd_env_falls_back(self):
        env = os.environ.copy()
        env["MV_UE_CMD"] = ""
        code = "import contract.paths as p; print(p.UE_CMD)"
        r = subprocess.run([sys.executable, "-c", code], cwd=_MV, env=env,
                           capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(r.stdout.strip().endswith("UnrealEditor-Cmd.exe"))


class TestS02PathDefaults(unittest.TestCase):
    def test_auto_character_setup_default_tex_src(self):
        mod = _load("metahuman/auto_character_setup.py", "s02_auto_setup")
        tex_src = mod.AUTO_CONFIG["tex_src"]
        self.assertTrue(_under(tex_src, _PROJECT),
                        "默认贴图目录必须位于当前工程下，实际 %r" % tex_src)
        self.assertTrue(tex_src.endswith(
            os.path.join("SourMiku", "outfit_night")), tex_src)

    def test_auto_character_setup_tex_src_override(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.dict(os.environ, {"MV_TEX_SRC": tmp}):
                mod = _load("metahuman/auto_character_setup.py",
                            "s02_auto_setup_override")
            self.assertEqual(mod.AUTO_CONFIG["tex_src"], tmp)

    def test_auto_character_setup_scan_parts_missing_dir(self):
        mod = _load("metahuman/auto_character_setup.py", "s02_auto_setup_missing")
        with tempfile.TemporaryDirectory() as tmp:
            missing = os.path.join(tmp, "missing")
            with self.assertRaises(FileNotFoundError) as cm:
                mod.scan_parts(missing, "SourMiku-")
            self.assertIn("MV_TEX_SRC", str(cm.exception))

    def test_auto_character_setup_scan_parts_groups_prefix(self):
        mod = _load("metahuman/auto_character_setup.py", "s02_auto_setup_scan")
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("SourMiku-body.png", "SourMiku-face.jpg", "other.png"):
                with open(os.path.join(tmp, name), "wb") as f:
                    f.write(b"")
            parts = mod.scan_parts(tmp, "SourMiku-")
            self.assertEqual(sorted(parts), ["body", "face"])

    def test_animprobe_tex_dir_and_body_png_are_consistent(self):
        mod = _load("ue_material/ue_animprobe_materials.py",
                    "s02_animprobe_materials")
        self.assertTrue(_under(mod.TEX_DIR, _PROJECT), mod.TEX_DIR)
        self.assertEqual(mod.BODY_PNG,
                         os.path.join(mod.TEX_DIR, "SourMiku-body.png"))

    def test_animprobe_tex_dir_override(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.dict(os.environ, {"MV_TEX_DIR": tmp}):
                mod = _load("ue_material/ue_animprobe_materials.py",
                            "s02_animprobe_materials_override")
            self.assertEqual(mod.TEX_DIR, tmp)
            self.assertEqual(mod.BODY_PNG,
                             os.path.join(tmp, "SourMiku-body.png"))

    def test_pbr_loader_tex_src_under_project(self):
        mod = _load("ue_material/pbr_loader.py", "s02_pbr_loader")
        self.assertTrue(_under(mod.TEX_SRC, _PROJECT), mod.TEX_SRC)
        self.assertTrue(mod.TEX_SRC.endswith(
            os.path.join("SourMiku", "outfit_night")), mod.TEX_SRC)

    def test_material_templates_tex_dir_under_project(self):
        mod = _load("ue_material/ue_material_templates.py",
                    "s02_material_templates")
        self.assertTrue(_under(mod.TEX_DIR, _PROJECT), mod.TEX_DIR)


class TestRunPbrCheckSource(unittest.TestCase):
    def test_has_main_guard(self):
        src = _source("ue_material/run_pbr_check.py")
        self.assertIn('if __name__ == "__main__":', src)

    def test_import_does_not_run_ue(self):
        with mock.patch("subprocess.run") as run:
            _load("ue_material/run_pbr_check.py", "s02_run_pbr_check_import")
        run.assert_not_called()

    def test_writes_log_once(self):
        src = _source("ue_material/run_pbr_check.py")
        self.assertEqual(src.count("open(LOG"), 1)

    def test_exposes_environment_overrides(self):
        src = _source("ue_material/run_pbr_check.py")
        for key in ("MV_UE_CMD", "MV_UPROJECT", "MV_PBR_SCRIPT", "MV_PBR_LOG"):
            self.assertIn(key, src)


class TestStaticPathConstraints(unittest.TestCase):
    def test_post_import_check_uses_runtime_content_dir(self):
        src = _source("post_import_check.py")
        self.assertIn("project_content_dir", src)
        self.assertNotIn("D:/Project/VirtualStudio/Content/", src)

    def test_export_wuwa_manny_uses_assets(self):
        src = _source("export_wuwa_manny.py")
        self.assertIn("MV_WUWA_SOURCE", src)
        self.assertIn("MV_WUWA_OUT", src)
        self.assertIn("ASSETS", src)
        self.assertNotIn("D:/Project/VirtualStudio/Assets", src)

    def test_npr_fix_uses_contract_paths(self):
        src = _source("ue_material/ue_npr_fix.py")
        self.assertIn("from contract.paths import CONTENT, PROJECT, SAVED_MV", src)
        tree = _tree("ue_material/ue_npr_fix.py")
        literals = [
            n.value for n in ast.walk(tree)
            if isinstance(n, ast.Constant) and isinstance(n.value, str)
        ]
        self.assertFalse(
            [v for v in literals if v.startswith(r"D:\Project\VirtualStudio")],
            "ue_npr_fix.py 不应再硬编码工程绝对路径")

    def test_steps_exposes_chuying_overrides(self):
        src = _source("steps.py")
        self.assertIn("MV_CHUYING_TEXTURE_DIR", src)
        self.assertIn("MV_CHUYING_SEQ", src)

    def test_animprobe_does_not_default_to_old_assets_root(self):
        src = _source("ue_material/ue_animprobe_materials.py")
        self.assertNotIn(r"D:\Assets\mv\pro", src)

    def test_auto_setup_does_not_default_to_old_assets_root(self):
        src = _source("metahuman/auto_character_setup.py")
        self.assertNotIn(r"D:\Assets\mv\pro", src)

    def test_run_pbr_check_has_no_hardcoded_project_root(self):
        tree = _tree("ue_material/run_pbr_check.py")
        literals = [
            n.value for n in ast.walk(tree)
            if isinstance(n, ast.Constant) and isinstance(n.value, str)
        ]
        self.assertFalse(
            [v for v in literals if v.startswith(r"D:\Project\VirtualStudio")],
            "run_pbr_check.py 不应再硬编码工程绝对路径")


if __name__ == "__main__":
    unittest.main()

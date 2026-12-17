# -*- coding: utf-8 -*-
"""handoff_verify CLI 的字段级错误报告测试。"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

_MV = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
_VERIFY = os.path.join(_MV, "workflow", "s01_preprod", "handoff_verify.py")


def _run(manifest):
    return subprocess.run([sys.executable, _VERIFY, manifest],
                          capture_output=True, text=True, cwd=_MV)


class TestHandoffVerifyCLI(unittest.TestCase):
    def test_invalid_manifest_reports_field_names(self):
        with tempfile.TemporaryDirectory() as td:
            manifest = os.path.join(td, "manifest.json")
            with open(manifest, "w", encoding="utf-8") as f:
                json.dump({"mesh_asset": "", "manifest_version": 2}, f)
            proc = _run(manifest)
            out = proc.stdout + proc.stderr
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("mesh_asset", out)
            self.assertIn("manifest_version", out)

    def test_valid_manifest_with_meta_passes(self):
        with tempfile.TemporaryDirectory() as td:
            meta = os.path.join(td, "manifest.meta.json")
            with open(meta, "w", encoding="utf-8") as f:
                json.dump({"exporter": "test", "exported_at": "now",
                           "fingerprint": "fp"}, f)
            manifest = os.path.join(td, "manifest.json")
            with open(manifest, "w", encoding="utf-8") as f:
                json.dump({
                    "mesh_asset": "/Game/Characters/A/A",
                    "mesh_fbx": os.path.join(td, "A.fbx"),
                    "skeleton_asset": "/Game/Characters/A/Skeleton_A",
                    "skeleton_name": "Skeleton_A",
                    "anim_fbx_by_id": {},
                    "textures": [],
                    "morph_import": False,
                    "manifest_version": 1,
                    "meta_sidecar": meta,
                }, f)
            with open(os.path.join(td, "A.fbx"), "wb") as f:
                f.write(b"x")
            proc = _run(manifest)
            out = proc.stdout + proc.stderr
            self.assertEqual(proc.returncode, 0, out)
            self.assertIn("PASS", out)


if __name__ == "__main__":
    unittest.main()

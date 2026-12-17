# -*- coding: utf-8 -*-
import json
import os
import sys
import tempfile
import unittest

_MV = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
if _MV not in sys.path:
    sys.path.insert(0, _MV)

from contract.handoff import (  # noqa: E402
    MANIFEST_VERSION, HandoffModel, ManifestError, load_manifest,
    validate_handoff, write_manifest,
)


def _model(**kw):
    base = dict(mesh_asset="/Game/Characters/A/A",
                mesh_fbx="D:/handoff/A.fbx",
                skeleton_asset="/Game/Characters/A/Skeleton_A",
                skeleton_name="Skeleton_A",
                anim_fbx_by_id={},
                textures=(),
                morph_import=False,
                manifest_version=MANIFEST_VERSION)
    base.update(kw)
    return HandoffModel(**base)


class TestHandoff(unittest.TestCase):
    def test_valid_manifest_has_no_problems(self):
        self.assertEqual(validate_handoff(_model()), [])

    def test_missing_mesh_asset_is_reported(self):
        self.assertIn("mesh_asset 为空", validate_handoff(_model(mesh_asset="")))

    def test_wrong_version_is_reported(self):
        problems = validate_handoff(_model(manifest_version=99))
        self.assertTrue(any("manifest_version" in p for p in problems))

    def test_morph_without_skeleton_is_reported(self):
        problems = validate_handoff(
            _model(skeleton_asset=None, skeleton_name="", morph_import=True))
        self.assertTrue(any("morph_import" in p for p in problems))

    def test_roundtrip_preserves_paths(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "manifest.json")
            write_manifest(_model(anim_fbx_by_id={"dance": "D:/a.fbx"}), path)
            h = load_manifest(path)
            self.assertEqual(h.anim_fbx_by_id, {"dance": "D:/a.fbx"})
            self.assertEqual(h.manifest_version, MANIFEST_VERSION)

    def test_load_rejects_invalid_manifest(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "manifest.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump({"mesh_asset": "", "manifest_version": 1}, f)
            with self.assertRaises(ManifestError):
                load_manifest(path)


if __name__ == "__main__":
    unittest.main()

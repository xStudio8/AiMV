# -*- coding: utf-8 -*-
"""handoff v1 meta sidecar 契约测试（纯数据，无 unreal/bpy）。

模块功能：锁定 meta sidecar 的存在性、必填字段和 manifest roundtrip。
"""
import json
import os
import sys
import tempfile
import unittest

_MV = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
if _MV not in sys.path:
    sys.path.insert(0, _MV)
_TOOLS = os.path.join(_MV, "tools")
if _TOOLS not in sys.path:
    sys.path.insert(0, _TOOLS)

from contract.handoff import (  # noqa: E402
    MANIFEST_VERSION, HandoffModel, load_manifest, validate_handoff,
    write_manifest,
)
from dcc_blender.write_handoff import write_handoff  # noqa: E402


def _model(meta_sidecar=""):
    return HandoffModel(
        mesh_asset="/Game/Characters/A/A",
        mesh_fbx="D:/handoff/A.fbx",
        skeleton_asset="/Game/Characters/A/Skeleton_A",
        skeleton_name="Skeleton_A",
        anim_fbx_by_id={},
        textures=(),
        morph_import=False,
        manifest_version=MANIFEST_VERSION,
        meta_sidecar=meta_sidecar,
    )


class TestHandoffMetaSidecar(unittest.TestCase):
    def _write_meta(self, folder, payload):
        path = os.path.join(folder, "manifest.meta.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False)
        return path

    def test_valid_sidecar_passes(self):
        with tempfile.TemporaryDirectory() as td:
            meta = self._write_meta(td, {
                "exporter": "export_chuying_fbx",
                "exported_at": "2026-11-30T20:00:00+08:00",
                "fingerprint": "abc123",
            })
            self.assertEqual(validate_handoff(_model(meta)), [])

    def test_missing_sidecar_is_reported(self):
        problems = validate_handoff(_model("D:/missing/manifest.meta.json"))
        self.assertTrue(any("meta sidecar 不存在" in p for p in problems))

    def test_missing_required_key_is_reported(self):
        with tempfile.TemporaryDirectory() as td:
            meta = self._write_meta(td, {"exporter": "x", "exported_at": "now"})
            problems = validate_handoff(_model(meta))
            self.assertTrue(any("fingerprint" in p for p in problems))

    def test_invalid_json_is_reported(self):
        with tempfile.TemporaryDirectory() as td:
            meta = os.path.join(td, "manifest.meta.json")
            with open(meta, "w", encoding="utf-8") as f:
                f.write("{not-json")
            problems = validate_handoff(_model(meta))
            self.assertTrue(any("meta sidecar JSON 无效" in p for p in problems))

    def test_roundtrip_preserves_meta_path(self):
        with tempfile.TemporaryDirectory() as td:
            meta = self._write_meta(td, {
                "exporter": "x", "exported_at": "now", "fingerprint": "f"})
            path = os.path.join(td, "manifest.json")
            write_manifest(_model(meta), path)
            loaded = load_manifest(path)
            self.assertEqual(loaded.meta_sidecar, meta)

    def test_write_handoff_emits_valid_meta_sidecar(self):
        with tempfile.TemporaryDirectory() as td:
            fbx = os.path.join(td, "A.fbx")
            with open(fbx, "wb") as f:
                f.write(b"fbx")
            path = os.path.join(td, "handoff.json")
            write_handoff(
                path, "/Game/Characters/A/A", fbx,
                skeleton_asset="/Game/Characters/A/Skeleton_A",
                skeleton_name="Skeleton_A", exporter="test-export")
            loaded = load_manifest(path)
            self.assertEqual(loaded.meta_sidecar,
                             os.path.join(td, "handoff.meta.json"))
            self.assertEqual(validate_handoff(loaded), [])
            with open(loaded.meta_sidecar, encoding="utf-8") as f:
                meta = json.load(f)
            for key in ("exporter", "exported_at", "fingerprint"):
                self.assertTrue(meta.get(key), "meta 缺少字段: %s" % key)

    def test_write_handoff_marks_previous_manifest_as_historical(self):
        with tempfile.TemporaryDirectory() as td:
            fbx = os.path.join(td, "A.fbx")
            with open(fbx, "wb") as f:
                f.write(b"fbx")
            path = os.path.join(td, "handoff.json")
            write_handoff(
                path, "/Game/Characters/A/A", fbx,
                skeleton_asset="/Game/Characters/A/Skeleton_A",
                skeleton_name="Skeleton_A", exporter="first")
            write_handoff(
                path, "/Game/Characters/A/A", fbx,
                skeleton_asset="/Game/Characters/A/Skeleton_A",
                skeleton_name="Skeleton_A", exporter="second")
            history = [os.path.join(td, n) for n in os.listdir(td)
                       if ".historical." in n and n.endswith(".json")]
            self.assertTrue(history, "重复导出必须保留历史清单副本")
            with open(history[0], encoding="utf-8") as f:
                old = json.load(f)
            self.assertTrue(old.get("historical"))
            self.assertEqual(old.get("superseded_by"), "handoff.json")
            with open(history[0][:-5] + ".meta.json", encoding="utf-8") as f:
                old_meta = json.load(f)
            self.assertEqual(old_meta.get("status"), "historical")


if __name__ == "__main__":
    unittest.main()

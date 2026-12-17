# -*- coding: utf-8 -*-
"""ue.pipeline 的入口契约：manifest 路由 + handoff → cfg 映射（fake unreal）。"""
import os
import sys
import types
import unittest
from unittest import mock

_MV = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
if _MV not in sys.path:
    sys.path.insert(0, _MV)

if "unreal" not in sys.modules:
    _fake = types.ModuleType("unreal")
    _fake.EditorAssetLibrary = type("EditorAssetLibrary", (), {})
    _fake.log = lambda *a, **k: None
    sys.modules["unreal"] = _fake

from contract.handoff import HandoffModel  # noqa: E402
from ue import pipeline  # noqa: E402


def _handoff():
    return HandoffModel(mesh_asset="/Game/Characters/NPR/Fritia/Fritia",
                        mesh_fbx="D:/f.fbx", skeleton_asset=None, skeleton_name="SK")


def _sections():
    return {"song": "彩虹节拍", "audio": "/Game/MV/Music/彩虹节拍音频", "fps": 30}


class TestBuildCfg(unittest.TestCase):
    def test_maps_anims_music_and_outfit(self):
        cfg = pipeline.build_cfg(_handoff(), _sections(),
                                 {"anims": {"expression": "/A/E", "dance": "/A/D"}})
        self.assertEqual(cfg["DANCE_ANIM"], "/A/D")
        self.assertEqual(cfg["EXPR_ANIM"], "/A/E")
        self.assertEqual(cfg["MUSIC"], "/Game/MV/Music/彩虹节拍音频")
        self.assertEqual(cfg["CHAR_MESH"], _handoff().mesh_asset)
        self.assertEqual(cfg["FPS"], 30)
        self.assertTrue(cfg["STAGE_MAP"].startswith("/Game/"))
        self.assertTrue(cfg["ACTOR_LABEL"])

    def test_no_anims_raises(self):
        with self.assertRaises(RuntimeError):
            pipeline.build_cfg(_handoff(), _sections(), {"anims": {}})

    def test_cfg_uses_official_stage_base_from_config(self):
        imported = {"anims": {"dance": "/A/D"}}
        cfg = pipeline.build_cfg(_handoff(), _sections(), imported, song_id="rainbow")
        self.assertEqual(cfg["STAGE_MAP"], "/Game/MV/Maps/MV_Stage_rainbow")
        self.assertEqual(cfg["STAGE_BASE"],
                         "/Game/Virtual_Studio_Kit/Maps/TrackerlessStudio")


class TestStageLoading(unittest.TestCase):
    def test_load_stage_before_bindings(self):
        with mock.patch.object(pipeline.unreal.EditorAssetLibrary,
                               "does_asset_exist", return_value=True,
                               create=True), \
             mock.patch.object(pipeline.unreal, "get_editor_subsystem",
                               side_effect=RuntimeError("no subsystem"),
                               create=True), \
             mock.patch.object(pipeline.unreal, "EditorLevelLibrary",
                               type("EditorLevelLibrary", (), {
                                   "load_level": lambda path: True,
                               }), create=True):
            loaded = pipeline.load_stage_for_bindings(
                {"STAGE_MAP": "/Game/MV/Maps/MV_Stage"})
        self.assertEqual(loaded, "/Game/MV/Maps/MV_Stage")

    def test_missing_stage_fails_fast(self):
        with mock.patch.object(pipeline.unreal.EditorAssetLibrary,
                               "does_asset_exist", return_value=False,
                               create=True):
            with self.assertRaises(RuntimeError):
                pipeline.load_stage_for_bindings(
                    {"STAGE_MAP": "/Game/MV/Maps/Missing"})


class TestMainDispatch(unittest.TestCase):
    def setUp(self):
        self._orig = pipeline.run_handoff
        self.calls = []
        pipeline.run_handoff = lambda p, **k: self.calls.append(p) or True

    def tearDown(self):
        pipeline.run_handoff = self._orig
        os.environ.pop("MV_HANDOFF", None)

    def test_manifest_arg_routes_to_handoff(self):
        self.assertEqual(pipeline.main(["--manifest", "h.json"]), 0)
        self.assertEqual(self.calls, ["h.json"])

    def test_env_manifest_routes_to_handoff(self):
        os.environ["MV_HANDOFF"] = "env.json"
        self.assertEqual(pipeline.main([]), 0)
        self.assertEqual(self.calls, ["env.json"])

    def test_no_manifest_fails_fast(self):
        orig = pipeline.run_legacy
        pipeline.run_legacy = lambda *a, **k: self.fail("legacy must not run")
        try:
            with self.assertRaises(SystemExit) as cm:
                pipeline.main([])
        finally:
            pipeline.run_legacy = orig
        self.assertIn("缺少 handoff manifest", str(cm.exception.code))
        self.assertEqual(self.calls, [])


if __name__ == "__main__":
    unittest.main()

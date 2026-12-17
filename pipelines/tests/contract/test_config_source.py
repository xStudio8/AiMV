# -*- coding: utf-8 -*-
"""配置唯一源：Scripts/MV/config/<song_id>/ 生效，废弃快照不参与装配。"""
import json
import os
import sys
import tempfile
import unittest

_MV = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
if _MV not in sys.path:
    sys.path.insert(0, _MV)

from contract import paths  # noqa: E402
from contract.handoff import HandoffModel  # noqa: E402
from ue.stages.registry import build_assembly_plan  # noqa: E402


def _handoff():
    return HandoffModel(
        mesh_asset="/Game/Characters/Config/Config",
        mesh_fbx="D:/handoff/Config.fbx",
        skeleton_asset="/Game/Characters/Config/Skeleton_Config",
        skeleton_name="Skeleton_Config",
    )


def _sections(end_sec):
    return {
        "song": "cfgtest",
        "audio": "/Game/MV/Music/CfgTest",
        "fps": 30,
        "sections": [
            {"id": "a", "start": 0, "end": end_sec, "cam": "MV_Cam_Wide"},
        ],
    }


def _write_config(root, end_sec):
    song_dir = os.path.join(root, "cfgtest")
    os.makedirs(song_dir, exist_ok=True)
    with open(os.path.join(song_dir, "song.json"), "w", encoding="utf-8") as f:
        json.dump({"song_id": "cfgtest", "music_asset": "/Game/MV/Music/CfgTest"}, f)
    with open(os.path.join(song_dir, "sections.json"), "w", encoding="utf-8") as f:
        json.dump(_sections(end_sec), f)
    return song_dir


class TestConfigSource(unittest.TestCase):
    def test_section_duration_change_updates_frame_range(self):
        with tempfile.TemporaryDirectory() as td:
            root = os.path.join(td, "Scripts", "MV", "config")
            _write_config(root, 5)
            first = build_assembly_plan("cfgtest", _handoff(), config_root=root)
            self.assertEqual(first["frame_end"], 150)

            _write_config(root, 7)
            second = build_assembly_plan("cfgtest", _handoff(), config_root=root)
            self.assertEqual(second["frame_end"], 210)
            self.assertEqual(
                os.path.normcase(second["config_source"]),
                os.path.normcase(os.path.join(root, "cfgtest")))

    def test_deprecated_content_config_is_never_read(self):
        with tempfile.TemporaryDirectory() as td:
            root = os.path.join(td, "Scripts", "MV", "config")
            _write_config(root, 5)
            deprecated = os.path.join(td, "Content", "MV", "Config")
            os.makedirs(deprecated, exist_ok=True)
            with open(os.path.join(deprecated, "sections.json"), "w", encoding="utf-8") as f:
                json.dump(_sections(99), f)
            plan = build_assembly_plan("cfgtest", _handoff(), config_root=root)
            self.assertEqual(plan["frame_end"], 150)
            self.assertNotIn("Content", plan["config_source"])

    def test_registry_source_has_no_content_config_lookup(self):
        with open(os.path.join(_MV, "ue", "stages", "registry.py"),
                  encoding="utf-8") as f:
            source = f.read()
        self.assertNotIn("Content/MV/Config", source)
        self.assertIn("SECTIONS_FILE = \"sections.json\"", source)

    def test_layout_stage_base_is_official_template(self):
        allowed = set(paths.OFFICIAL_STAGE_BASES.values())
        found = 0
        for song_id in sorted(os.listdir(paths.CONFIG_ROOT)):
            layout = os.path.join(paths.CONFIG_ROOT, song_id, "layout.json")
            if not os.path.isfile(layout):
                continue
            with open(layout, encoding="utf-8") as f:
                data = json.load(f)
            self.assertIn(data.get("stage_base"), allowed, song_id)
            found += 1
        self.assertGreater(found, 0)
        self.assertEqual(paths.stage_base("rainbow"),
                         "/Game/Virtual_Studio_Kit/Maps/TrackerlessStudio")


if __name__ == "__main__":
    unittest.main()

# -*- coding: utf-8 -*-
"""歌曲绑定对账测试：MATCH/DRIFT/MISSING、来源路径、负例自检与只读自证。"""
import json
import os
import sys
import tempfile
import unittest

_MV = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
if _MV not in sys.path:
    sys.path.insert(0, _MV)

from workflow.s01_preprod.verify_song_bindings import negative_selftest, verify_bindings  # noqa: E402


class TestVerifySongBindings(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.mv = os.path.join(self.tmp.name, "Scripts", "MV")
        self.config = os.path.join(self.mv, "config")
        self.contract = os.path.join(self.mv, "contract")
        self.presets = os.path.join(self.mv, "asset", "config", "character_presets")
        self.render_dir = os.path.join(self.mv, "workflow", "s11_render")
        self.render_config = os.path.join(self.render_dir, "render_config.py")
        for path in (self.config, self.contract, self.presets, self.render_dir):
            os.makedirs(path, exist_ok=True)
        self._build_fixture()
        self.kwargs = {
            "mv_root": self.mv,
            "config_root": self.config,
            "contract_root": self.contract,
            "preset_root": self.presets,
            "render_config_path": self.render_config,
        }

    def _write(self, path, text):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def _write_json(self, path, data):
        self._write(path, json.dumps(data, ensure_ascii=False, indent=2))

    def _build_fixture(self, preset_asset="/Game/A", include_master=True):
        song_dir = os.path.join(self.config, "demo")
        os.makedirs(song_dir, exist_ok=True)
        self._write_json(os.path.join(song_dir, "song.json"), {
            "song_id": "demo", "title": "演示曲",
            "characters": [{"model": "/Game/A", "label": "A"}],
        })
        self._write_json(os.path.join(song_dir, "render.json"), {
            "master_seq": "/Game/Seq/A",
        })
        self._write_json(os.path.join(song_dir, "layout.json"), {
            "stage_map_path": "/Game/Maps/A",
        })
        self._write_json(os.path.join(self.contract, "outfit_map.json"), {
            "演示曲": {"char_mesh": "/Game/A", "actor_label": "A",
                    "stage_map": "/Game/Maps/A"},
        })
        self._write_json(os.path.join(self.presets, "演示曲.json"), {
            "base_asset": preset_asset, "preset_id": "demo",
        })
        if include_master:
            self._write(self.render_config,
                        'SONG_MASTER = {"演示曲": "/Game/Seq/A"}\n')
        else:
            self._write(self.render_config, "# no SONG_MASTER\n")

    def _snapshot(self):
        out = {}
        for cur, _dirs, files in os.walk(self.mv):
            for name in files:
                path = os.path.join(cur, name)
                with open(path, "rb") as f:
                    out[os.path.relpath(path, self.mv)] = (
                        os.stat(path).st_mtime_ns, f.read())
        return out

    def test_match_report_lists_all_sources(self):
        report = verify_bindings(**self.kwargs)
        self.assertEqual(report["schema"], "mv-song-bindings/v1")
        self.assertEqual(report["verdict"], "PASS")
        self.assertEqual(report["counts"]["DRIFT"], 0)
        self.assertEqual(report["counts"]["MISSING"], 0)
        character = next(i for i in report["items"] if i["field"] == "character")
        self.assertEqual(character["verdict"], "MATCH")
        joined = " ".join(s["path"] for s in character["sources"])
        for name in ("outfit_map.json", "character_presets", "song.json"):
            self.assertIn(name, joined)
        master = next(i for i in report["items"] if i["field"] == "master_sequence")
        joined = " ".join(s["path"] for s in master["sources"])
        self.assertIn("render.json", joined)
        self.assertIn("render_config.py", joined)
        stage = next(i for i in report["items"] if i["field"] == "stage_map")
        self.assertTrue(any("layout.json" in s["path"] for s in stage["sources"]))

    def test_drift_fixture_fails_with_source_values(self):
        self._build_fixture(preset_asset="/Game/B")
        report = verify_bindings(**self.kwargs)
        self.assertEqual(report["verdict"], "FAIL")
        character = next(i for i in report["items"] if i["field"] == "character")
        self.assertEqual(character["verdict"], "DRIFT")
        values = {s["value"] for s in character["sources"]}
        self.assertIn("/Game/A", values)
        self.assertIn("/Game/B", values)
        self.assertIn("不一致", character["detail"])

    def test_missing_source_is_reported(self):
        self._build_fixture(include_master=False)
        report = verify_bindings(**self.kwargs)
        self.assertEqual(report["verdict"], "FAIL")
        master = next(i for i in report["items"] if i["field"] == "master_sequence")
        self.assertEqual(master["verdict"], "MISSING")
        self.assertIn("缺少来源", master["detail"])

    def test_repeated_runs_are_read_only_and_stable(self):
        before = self._snapshot()
        first = verify_bindings(**self.kwargs)
        second = verify_bindings(**self.kwargs)
        for report in (first, second):
            report.pop("generated")
        self.assertEqual(first, second)
        self.assertEqual(before, self._snapshot())

    def test_negative_selftest_detects_conflict(self):
        result = negative_selftest()
        self.assertEqual(result["verdict"], "FAIL")
        self.assertGreater(result["counts"]["DRIFT"], 0)
        self.assertTrue(any(i["verdict"] == "DRIFT" for i in result["items"]))


if __name__ == "__main__":
    unittest.main()

# -*- coding: utf-8 -*-
"""多歌曲批量 MV 工作流测试：五阶段真实检查、SEC 缺失、汇总 verdict。"""
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

_MV = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _MV not in sys.path:
    sys.path.insert(0, _MV)

from pipelines.orchestration import mv_pipeline_batch as batch
from contract import character_preset

SONG = "测试曲"
BASE_ASSET = "/Game/Characters/Test/Model"
DANCE_ANIM = "/Game/Characters/Motions/TestAnim"


def _write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)


def _touch(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write("uasset")


def _make_project(root, *, drop_sec=False):
    """构造最小但完整的合成工程，返回 (project_root, mv_root)。"""
    project = os.path.join(root, "Project")
    mv = os.path.join(project, "Scripts", "MV")

    preset = character_preset.CharacterPreset(
        preset_id="test", version=1, source="metahuman", base_asset=BASE_ASSET)
    character_preset.write_character_preset(
        preset, os.path.join(mv, "asset", "config", "character_presets", SONG + ".json"))

    sections = {
        "song": SONG, "audio": "/Game/MV/Music/%s音频" % SONG, "fps": 30,
        "sections": [
            {"id": "Intro", "start": 0.0, "end": 10.0},
            {"id": "Chorus", "start": 10.0, "end": 20.0},
        ],
    }
    _write_json(os.path.join(
        mv, "workflow", "s01_preprod", "examples", SONG + ".json"), sections)

    _touch(os.path.join(
        project, "Content", "Animations", "GASP", "Animations", "Walk", "A.uasset"))
    _touch(batch.game_path_to_disk(DANCE_ANIM, project))

    seq = os.path.join(project, "Content", "MV", "Sequences", SONG, "Sections")
    _touch(os.path.join(seq, "MV_Master_Model.uasset"))
    for sid in ("Intro", "Chorus"):
        if drop_sec and sid == "Chorus":
            continue
        _touch(os.path.join(seq, "SEC_%s.uasset" % sid))

    _touch(os.path.join(project, "Content", "MV", "Music", SONG + "音频.uasset"))
    return project, mv


def _cfg(song_override=None):
    cfg = {
        "schema": "mv-song-checks/v1", "version": 1,
        "defaults": [dict(c) for c in batch.DEFAULT_CHECKS], "songs": {},
    }
    if song_override is not None:
        cfg["songs"][SONG] = song_override
    return cfg


class TestSongChecks(unittest.TestCase):
    def test_all_five_checks_pass_with_synthetic_assets(self):
        with tempfile.TemporaryDirectory() as td:
            project, mv = _make_project(td)
            checks = batch.check_song(SONG, project, mv, DANCE_ANIM)
            self.assertEqual([c["stage"] for c in checks], list(batch.STAGES))
            self.assertTrue(all(c["ok"] for c in checks),
                            [c for c in checks if not c["ok"]])
            self.assertIn("2 段", checks[0]["detail"])
            self.assertIn("preset_id=test", checks[1]["detail"])
            self.assertIn("SEC_need=2/2 extras=0 missing=[]", checks[3]["detail"])

    def test_missing_sec_asset_fails_s3_only(self):
        with tempfile.TemporaryDirectory() as td:
            project, mv = _make_project(td, drop_sec=True)
            checks = batch.check_song(SONG, project, mv, DANCE_ANIM)
            self.assertEqual(len(checks), 5)
            self.assertFalse(checks[3]["ok"])
            self.assertIn("SEC_need=1/2", checks[3]["detail"])
            self.assertIn("missing=['sec_chorus']", checks[3]["detail"])
            self.assertTrue(all(c["ok"] for i, c in enumerate(checks) if i != 3))


class TestSongChecksConfig(unittest.TestCase):
    def test_load_song_checks_rejects_bad_kind(self):
        with tempfile.TemporaryDirectory() as td:
            cfg = _cfg()
            cfg["defaults"][0]["kind"] = "bogus_kind"
            path = os.path.join(td, "song_checks.json")
            _write_json(path, cfg)
            with self.assertRaises(ValueError):
                batch.load_song_checks(path)

    def test_song_override_skip_removes_check(self):
        with tempfile.TemporaryDirectory() as td:
            project, mv = _make_project(td)
            checks = batch.check_song(
                SONG, project, mv, DANCE_ANIM, cfg=_cfg({"skip": ["S4"]}))
            self.assertEqual(len(checks), 4)
            self.assertEqual([c["stage"] for c in checks], ["S0", "S1", "S2", "S3"])

    def test_expected_sections_mismatch_fails(self):
        with tempfile.TemporaryDirectory() as td:
            project, mv = _make_project(td)
            checks = batch.check_song(
                SONG, project, mv, DANCE_ANIM,
                cfg=_cfg({"expect": {"S0": {"sections": 99}}}))
            self.assertFalse(checks[0]["ok"])
            self.assertIn("expected", checks[0]["detail"])


class TestSummary(unittest.TestCase):
    def test_summary_verdict_fail_when_any_check_fails(self):
        with tempfile.TemporaryDirectory() as td:
            project, mv = _make_project(td, drop_sec=True)
            checks = batch.check_song(SONG, project, mv, DANCE_ANIM)
            summary = batch.summarize([(SONG, checks)], sources=[SONG])
            self.assertEqual(summary["verdict"], "FAIL")
            self.assertEqual(summary["counts"]["FAIL"], 1)
            self.assertEqual(summary["counts"]["by_stage"]["S3"]["FAIL"], 1)

    def test_run_batch_returns_one_and_writes_report_on_failure(self):
        with tempfile.TemporaryDirectory() as td:
            project, mv = _make_project(td, drop_sec=True)
            report = os.path.join(td, "report.json")
            with redirect_stdout(io.StringIO()):
                rc = batch.run_batch(
                    [SONG], project, mv, dance_anim=DANCE_ANIM, report_path=report)
            self.assertEqual(rc, 1)
            with open(report, encoding="utf-8") as f:
                data = json.load(f)
            self.assertEqual(data["generator"], "song_pipeline_batch")
            self.assertEqual(data["verdict"], "FAIL")


if __name__ == "__main__":
    unittest.main()

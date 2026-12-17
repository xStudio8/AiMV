# -*- coding: utf-8 -*-
"""短剧扩展离线回归：分场契约、资产匹配、计划/主干命令、TTS、口型、上游映射。

模块功能：用临时目录覆盖短剧链的非平凡分支（校验、duckdb 缺失回退、
字幕起点、handoff v1 边界、显式失败），不启动 UE/Blender。
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from unittest import mock
import wave
from types import SimpleNamespace

_MV = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _MV not in sys.path:
    sys.path.insert(0, _MV)

import contract.drama_asset_catalog as catalog_mod  # noqa: E402
import contract.drama_sections as drama_sections  # noqa: E402
import contract.sections as mv_sections  # noqa: E402
from pipelines.drama import drama_episode_pipeline, drama_handoff  # noqa: E402
from workflow.s01_preprod.novel_adapters import novel_to_sections  # noqa: E402
from workflow.s04_anim.lipsync import audio_to_lipsync  # noqa: E402
from workflow.s12_post.tts_adapters import tts_client  # noqa: E402


def _write_json(path, data):
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
    return path


def _script():
    return drama_sections.DramaScript(
        title="试片", fps=24, shots=[
            drama_sections.Shot(
                shot_id="S1", location="洞府", mood="幽寂",
                characters=["剑修"], dialogue="第一句",
                camera={"lens_mm": 35, "move": "fixed"}, duration_sec=2.0),
            drama_sections.Shot(
                shot_id="S2", location="宗门大殿", mood="庄严",
                characters=["剑修"], dialogue="",
                camera={"lens_mm": 50, "move": "dolly"}, duration_sec=3.0),
        ])


def _shot_assets():
    return {"schema": "drama-asset-catalog/v1", "shots": {
        "S1": {"scene": {"asset_id": "/Game/Set/Cave", "path": "/Game/Set/Cave"},
               "characters": [{"name": "剑修", "asset_id": "/Game/Char/Shinbi",
                               "path": "/Game/Char/Shinbi"}]},
        "S2": {"scene": {"asset_id": "/Game/Set/Temple", "path": "/Game/Set/Temple"},
               "characters": [{"name": "剑修", "asset_id": "/Game/Char/Shinbi",
                               "path": "/Game/Char/Shinbi"}]},
    }}


class TestDramaSections(unittest.TestCase):
    def test_roundtrip_and_frame_table(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "drama_sections.json")
            _script().dump(path)
            loaded = drama_sections.DramaScript.load(path)
            self.assertEqual(loaded.total_frames(), 120)
            self.assertEqual([row["start_frame"] for row in loaded.timeline()],
                             [0, 48])
            self.assertIn("TOTAL = 120 frames", loaded.frame_table())

    def test_invalid_rejected_and_extra_keys_tolerated(self):
        bad = drama_sections.DramaScript(
            title="", fps=0, shots=[
                drama_sections.Shot(shot_id="S1", duration_sec=0),
                drama_sections.Shot(shot_id="S1", duration_sec=-1),
            ])
        self.assertGreaterEqual(len(bad.validate()), 3)
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(drama_sections.DramaError):
                bad.dump(os.path.join(tmp, "bad.json"))
            path = _write_json(os.path.join(tmp, "extra.json"), {
                "title": "t", "fps": 24,
                "shots": [{"shot_id": "S1", "location": "x",
                           "duration_sec": 1, "unknown": "ignored"}],
            })
            loaded = drama_sections.DramaScript.load(path)
            self.assertEqual(loaded.shots[0].shot_id, "S1")

    def test_safe_name_collision_rejected(self):
        bad = drama_sections.DramaScript(
            title="t", fps=24, shots=[
                drama_sections.Shot(shot_id="A/B", duration_sec=1.0),
                drama_sections.Shot(shot_id="A_B", duration_sec=1.0),
            ])
        self.assertTrue(any("归一化" in error for error in bad.validate()))
        case = drama_sections.DramaScript(
            title="t", fps=24, shots=[
                drama_sections.Shot(shot_id="A", duration_sec=1.0),
                drama_sections.Shot(shot_id="a", duration_sec=1.0),
            ])
        self.assertTrue(any("归一化" in error for error in case.validate()))

    def test_subframe_duration_rejected(self):
        bad = drama_sections.DramaScript(
            title="t", fps=24, shots=[
                drama_sections.Shot(shot_id="S1", duration_sec=0.01),
            ])
        self.assertTrue(any("至少 1 帧" in error for error in bad.validate()))


class TestAssetCatalog(unittest.TestCase):
    def test_scan_id_normalized_and_match_without_duckdb(self):
        raw = {"assets": [
            {"id": "/Game/Set/Cave.Cave", "name": "Cave",
             "path": "/Game/Set/Cave", "type": "scene",
             "tags": ["幽寂", "古风"]},
            {"id": "/Game/Char/Shinbi.Shinbi", "name": "Shinbi",
             "path": "/Game/Char/Shinbi", "type": "character",
             "archetype": "剑修", "tags": ["清冷"]},
        ]}
        with tempfile.TemporaryDirectory() as tmp:
            raw_path = _write_json(os.path.join(tmp, "scan.json"), raw)
            db = os.path.join(tmp, "assets.duckdb")
            actual = catalog_mod.build_catalog(raw_path, db)
            self.assertTrue(os.path.isfile(actual))
            catalog = catalog_mod.open_catalog(db)
            self.assertEqual(len(catalog), 2)
            result = catalog_mod.match_script(
                {"shots": [{"shot_id": "S1", "mood": "幽寂",
                            "characters": ["剑修"]}]}, catalog)
            binding = result["shots"]["S1"]
            self.assertEqual(binding["scene"]["path"], "/Game/Set/Cave")
            self.assertEqual(binding["characters"][0]["asset_id"],
                             "/Game/Char/Shinbi.Shinbi")

    def test_location_beats_mood_for_scene(self):
        catalog = catalog_mod.Catalog([
            {"asset_id": "/Game/Set/Cave", "name": "Cave", "type": "scene",
             "tags": ["幽寂"]},
            {"asset_id": "/Game/Set/Temple", "name": "宗门大殿", "type": "scene",
             "tags": ["庄严"]},
        ])
        result = catalog_mod.match_script(
            {"shots": [{"shot_id": "S1", "mood": "幽寂",
                        "location": "宗门大殿"}]}, catalog)
        self.assertEqual(result["shots"]["S1"]["scene"]["asset_id"],
                         "/Game/Set/Temple")

    def test_type_filter_does_not_fallback_to_character(self):
        catalog = catalog_mod.Catalog([
            {"asset_id": "/Game/Char/Only", "type": "character"},
        ])
        self.assertEqual(catalog.match({"type": "scene"}), [])

    def test_missing_json_path_is_not_duplicated(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = os.path.join(tmp, "missing.json")
            with self.assertRaises(FileNotFoundError) as ctx:
                catalog_mod.open_catalog(missing)
            self.assertNotIn("missing.json.json", str(ctx.exception))


class TestDramaHandoff(unittest.TestCase):
    def test_make_plan_and_sections(self):
        with tempfile.TemporaryDirectory() as tmp:
            sections_path = os.path.join(tmp, "drama_sections.json")
            _script().dump(sections_path)
            assets_path = _write_json(os.path.join(tmp, "shot_assets.json"),
                                      _shot_assets())
            audio = os.path.join(tmp, "ep.wav")
            with open(audio, "wb") as handle:
                handle.write(b"RIFF")
            plan_path, sections_out = drama_handoff.make_plan(
                assets_path, sections_path, "ep01", tmp, audio_path=audio)
            with open(plan_path, encoding="utf-8") as handle:
                plan = json.load(handle)
            self.assertEqual(plan["schema"], "drama-plan/v1")
            self.assertEqual(plan["total_frames"], 150)
            self.assertEqual(plan["shots"][1]["start_frame"], 60)
            assert sections_out is not None
            with open(sections_out, encoding="utf-8") as handle:
                sections = json.load(handle)
            self.assertEqual(mv_sections.validate(sections), [])
            commands = drama_handoff.build_commands(
                os.path.join(tmp, "handoff_manifest.json"), sections_out, "ep01")
            self.assertEqual(len(commands), 3)
            self.assertIn("--sections", commands[1])
            self.assertTrue(commands[0].startswith('"'))
            with self.assertRaises(ValueError):
                drama_handoff.make_plan(
                    assets_path, sections_path, "ep01", tmp, fps=30.9)

    def test_missing_binding_fails_loudly(self):
        with tempfile.TemporaryDirectory() as tmp:
            sections_path = os.path.join(tmp, "drama_sections.json")
            _script().dump(sections_path)
            assets_path = _write_json(os.path.join(tmp, "shot_assets.json"),
                                      {"shots": {}})
            with self.assertRaises(ValueError):
                drama_handoff.make_plan(assets_path, sections_path, "ep01", tmp)
            bad_assets = _shot_assets()
            bad_assets["shots"]["S1"]["characters"] = "剑修"
            bad_path = _write_json(os.path.join(tmp, "bad_assets.json"),
                                   bad_assets)
            with self.assertRaises(ValueError):
                drama_handoff.make_plan(bad_path, sections_path, "ep01", tmp)
            bad_assets["shots"]["S1"]["characters"] = {}
            bad_path = _write_json(os.path.join(tmp, "bad_assets.json"),
                                   bad_assets)
            with self.assertRaises(ValueError):
                drama_handoff.make_plan(bad_path, sections_path, "ep01", tmp)

    def test_missing_audio_does_not_write_partial_plan(self):
        with tempfile.TemporaryDirectory() as tmp:
            sections_path = os.path.join(tmp, "drama_sections.json")
            _script().dump(sections_path)
            assets_path = _write_json(os.path.join(tmp, "shot_assets.json"),
                                      _shot_assets())
            with self.assertRaises(ValueError):
                drama_handoff.make_plan(
                    assets_path, sections_path, "ep01", tmp,
                    audio_path=os.path.join(tmp, "missing.wav"))
            self.assertFalse(os.path.exists(os.path.join(tmp, "drama_plan.json")))


class TestTTS(unittest.TestCase):
    def test_mock_cues_use_shot_start_not_wav_drift(self):
        script = {"shots": [
            {"shot_id": "S1", "duration_sec": 2.0, "dialogue": "甲"},
            {"shot_id": "S2", "duration_sec": 5.0, "dialogue": ""},
            {"shot_id": "S3", "duration_sec": 4.0, "dialogue": "乙"},
        ]}
        with tempfile.TemporaryDirectory() as tmp:
            client = tts_client.TTSClient("mock")
            cues = tts_client.build_cues(
                script, tmp,
                synth=lambda text, wav, dur: client.synth(
                    text, wav, target_sec=dur))
            self.assertEqual((cues[0]["start"], cues[0]["end"]), (0.0, 2.0))
            self.assertEqual((cues[1]["start"], cues[1]["end"]), (7.0, 11.0))
            srt = tts_client.gen_srt(cues, os.path.join(tmp, "drama.srt"))
            with open(srt, encoding="utf-8") as handle:
                text = handle.read()
            self.assertIn("00:00:07,000 --> 00:00:11,000", text)

    def test_payload_config_and_audio_response(self):
        class Response:
            headers = {"content-type": "audio/wav"}
            content = b"RIFFdata"
            def raise_for_status(self):
                return None

        class Session:
            def __init__(self):
                self.payload = None
            def post(self, url, json=None, headers=None, timeout=None):
                self.payload = json
                return Response()

        session = Session()
        client = tts_client.TTSClient(
            "indextts", base="http://127.0.0.1:9",
            config={"text_key": "tts_text"}, session=session)
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "a.wav")
            client.synth("你好", out, target_sec=1.2)
            assert session.payload is not None
            self.assertEqual(session.payload["tts_text"], "你好")
            self.assertEqual(session.payload["duration"], 1.2)
            with open(out, "rb") as handle:
                self.assertEqual(handle.read(), b"RIFFdata")
            with mock.patch.dict(sys.modules, {"requests": None}):
                client.synth("你好", os.path.join(tmp, "c.wav"),
                             target_sec=1.2)
        with self.assertRaises(ValueError):
            client.synth("  ", os.path.join(tmp, "b.wav"))

    def test_cosyvoice_raw_pcm_gets_wav_header(self):
        class Response:
            headers = {"content-type": "application/octet-stream"}
            content = b"\x00\x00" * 24000
            def raise_for_status(self):
                return None

        class Session:
            def post(self, url, json=None, headers=None, timeout=None):
                return Response()

        client = tts_client.TTSClient(
            "cosyvoice", base="http://127.0.0.1:9", session=Session())
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "pcm.wav")
            client.synth("你好", out, target_sec=1.0)
            with wave.open(out, "rb") as handle:
                self.assertEqual(handle.getnchannels(), 1)
                self.assertEqual(handle.getframerate(), 24000)
                self.assertEqual(handle.getnframes(), 24000)

    def test_invalid_duration_and_dialogue_fail_loudly(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                tts_client.build_cues(
                    {"shots": [{"shot_id": "S1", "duration_sec": "oops"}]}, tmp)
            with self.assertRaises(ValueError):
                tts_client.build_cues(
                    {"shots": [{"shot_id": "S2", "duration_sec": 1.0,
                                "dialogue": ["x"]}]}, tmp)
            with self.assertRaises(ValueError):
                tts_client.build_cues(
                    {"shots": [{"shot_id": "S3",
                                "duration_sec": float("nan")}]}, tmp)

    def test_sanitized_shot_id_is_shared_with_lipsync(self):
        script = {"title": "t", "shots": [{
            "shot_id": "S/1", "duration_sec": 1.0,
            "dialogue": "hi", "characters": ["剑修"]}]}
        with tempfile.TemporaryDirectory() as tmp:
            cues = tts_client.build_cues(
                script, tmp,
                synth=lambda text, wav, dur: tts_client.TTSClient("mock").synth(
                    text, wav, target_sec=dur))
            manifest = audio_to_lipsync.build_manifest(script, tmp, None)
            self.assertEqual(len(cues), 1)
            self.assertEqual(os.path.basename(manifest["jobs"][0]["wav"]),
                             "S_1.wav")
            self.assertEqual(manifest["jobs"][0]["out_anim"],
                             "/Game/Drama/Anim/Lipsync/LS_S_1")


class TestLipsync(unittest.TestCase):
    def test_whitespace_dialogue_is_not_a_job(self):
        sections = {"title": "t", "shots": [{
            "shot_id": "S1", "duration_sec": 1.0,
            "dialogue": "   ", "characters": ["剑修"]}]}
        with tempfile.TemporaryDirectory() as tmp:
            manifest = audio_to_lipsync.build_manifest(sections, tmp, None)
            self.assertEqual(manifest["jobs"], [])
            with self.assertRaises(ValueError):
                audio_to_lipsync.build_manifest(
                    {"shots": [{"shot_id": "S2", "duration_sec": 1.0,
                                "dialogue": ["x"], "characters": ["剑修"]}]},
                    tmp, None)

    def test_manifest_frames_and_explicit_failures(self):
        with tempfile.TemporaryDirectory() as tmp:
            wav = os.path.join(tmp, "S1.wav")
            tts_client.TTSClient("mock").synth("hi", wav, target_sec=2.0)
            sections = {"title": "t", "shots": [{
                "shot_id": "S1", "duration_sec": 2.0,
                "dialogue": "hi", "characters": ["剑修"]}]}
            out = os.path.join(tmp, "lipsync.json")
            manifest = audio_to_lipsync.build_manifest(
                sections, tmp, out)
            self.assertEqual(manifest["schema"], "lipsync-manifest/v1")
            self.assertEqual(manifest["fps"], 30)
            job = manifest["jobs"][0]
            self.assertEqual((job["start_frame"], job["end_frame"]), (0, 60))
            self.assertEqual(job["out_anim"], "/Game/Drama/Anim/Lipsync/LS_S1")
            with self.assertRaises(ValueError):
                audio_to_lipsync.build_manifest(
                    {"shots": [{"shot_id": "S2", "duration_sec": 1.0,
                                "dialogue": "x", "characters": ["剑修"]}]},
                    tmp, None, fps=30)
            with self.assertRaises(ValueError):
                audio_to_lipsync.build_manifest(
                    {"shots": [{"shot_id": "S1", "duration_sec": 1.0,
                                "dialogue": "x", "characters": []}]},
                    tmp, None, fps=30)
            with self.assertRaises(ValueError):
                audio_to_lipsync.build_manifest(
                    {"shots": []}, tmp, None, fps=29.97)
            with self.assertRaises(ValueError) as ctx:
                audio_to_lipsync.build_manifest(
                    {"shots": [{"shot_id": "S3", "duration_sec": 0.01,
                                "dialogue": "x", "characters": ["剑修"]}]},
                    tmp, None, fps=24, require_wav=False)
            self.assertIn("至少 1 帧", str(ctx.exception))

            two = audio_to_lipsync.build_manifest(
                {"shots": [
                    {"shot_id": "A", "duration_sec": 0.02,
                     "dialogue": "a", "characters": ["剑修"]},
                    {"shot_id": "B", "duration_sec": 0.02,
                     "dialogue": "b", "characters": ["剑修"]},
                ]}, tmp, None, fps=30, require_wav=False)
            self.assertEqual(
                [(job["start_frame"], job["end_frame"])
                 for job in two["jobs"]], [(0, 1), (1, 2)])
            with self.assertRaises(ValueError):
                audio_to_lipsync.build_manifest(
                    {"shots": [{"shot_id": "S4", "duration_sec": 1.0,
                                "dialogue": "x", "characters": "剑修"}]},
                    tmp, None, fps=30, require_wav=False)


class TestNovelMapping(unittest.TestCase):
    def test_scene_flatten_and_unique_ids(self):
        data = {"title": "试片", "scenes": [{
            "location": "洞府", "shots": [
                {"id": "S1", "chars": "凌霜,沈砚", "duration": "2秒"},
                {"id": "S1", "chars": ["剑修"], "duration": "4sec"},
            ]}]}
        script = novel_to_sections.from_story_shot_agent(data, fps=24)
        ids = [shot.shot_id for shot in script.shots]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(script.shots[0].characters, ["凌霜", "沈砚"])
        self.assertEqual(script.shots[0].duration_sec, 2.0)
        self.assertEqual(script.shots[1].duration_sec, 4.0)
        self.assertEqual(script.shots[0].location, "洞府")

    def test_zero_duration_and_bad_scene_shapes_fail(self):
        with self.assertRaises(drama_sections.DramaError):
            novel_to_sections.from_story_shot_agent(
                {"shots": [{"id": "S1", "duration_sec": 0}]}, fps=24)
        with self.assertRaises(drama_sections.DramaError):
            novel_to_sections.from_story_shot_agent(
                {"scenes": [{"shots": "bad"}]}, fps=24)
        with self.assertRaises(drama_sections.DramaError):
            novel_to_sections.from_story_shot_agent(
                {"scenes": [{"shots": [1]}]}, fps=24)
        script = novel_to_sections.from_story_shot_agent(
            {"scenes": [{"location": "洞府", "shots": [
                {"id": "S1", "location": None, "duration": 1}]}]}, fps=24)
        self.assertEqual(script.shots[0].location, "洞府")


class TestEpisodeSteps(unittest.TestCase):
    def _args(self, tmp, **over):
        values = dict(
            fps=24, out_dir=tmp, episode="ep01",
            novel_agent_json=os.path.join(tmp, "novel.json"),
            shot_assets="", scan_raw=os.path.join(tmp, "scan.json"),
            catalog_db=os.path.join(tmp, "assets.duckdb"),
            audio=os.path.join(tmp, "ep.wav"), tts_backend="indextts",
            tts_mock=True, audio_dir="", lipsync_backend="metahuman",
            allow_missing_wav=False, model_handoff="", ue_cmd="",
            uproject="", run_ue=False)
        values.update(over)
        return SimpleNamespace(**values)

    def test_build_steps_full_and_pre_matched(self):
        with tempfile.TemporaryDirectory() as tmp:
            steps = drama_episode_pipeline.build_steps(self._args(tmp))
            flat = [" ".join(step) for step in steps]
            self.assertTrue(any("match-script" in item for item in flat))
            self.assertTrue(any("drama_handoff.py make" in item for item in flat))
            self.assertTrue(any("tts_client.py" in item for item in flat))
            self.assertTrue(any("audio_to_lipsync.py" in item for item in flat))
            self.assertTrue(any("produce.py" in item for item in flat))
            lip = next(i for i, item in enumerate(flat)
                       if "audio_to_lipsync.py" in item)
            prod = next(i for i, item in enumerate(flat)
                        if "produce.py" in item)
            self.assertGreater(prod, lip)
            self.assertTrue(steps[0][-2:] == ["--fps", "24"])

            pre = self._args(tmp, shot_assets=os.path.join(tmp, "matched.json"))
            pre_steps = drama_episode_pipeline.build_steps(pre)
            self.assertFalse(any("match-script" in " ".join(step)
                                 for step in pre_steps))

    def test_model_handoff_requires_audio(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                drama_episode_pipeline.build_steps(self._args(
                    tmp, audio="", model_handoff=os.path.join(tmp, "h.json")))
            steps = drama_episode_pipeline.build_steps(self._args(
                tmp, model_handoff=os.path.join(tmp, "h.json")))
            self.assertTrue(any("assemble" in step for step in steps[-1]))


if __name__ == "__main__":
    unittest.main()

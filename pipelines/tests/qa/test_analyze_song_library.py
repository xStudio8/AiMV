# -*- coding: utf-8 -*-
"""歌曲库索引测试：过滤、元数据、配置关联、漂移候选与只读稳定性。"""
import json
import os
import sys
import tempfile
import unittest

_MV = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
if _MV not in sys.path:
    sys.path.insert(0, _MV)

from workflow.s01_preprod.analyze_song_library import analyze_library, classify_file  # noqa: E402


class TestAnalyzeSongLibrary(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = os.path.join(self.tmp.name, "Music")
        self.config = os.path.join(self.tmp.name, "config")
        os.makedirs(self.root, exist_ok=True)
        os.makedirs(os.path.join(self.root, "00课程"), exist_ok=True)
        os.makedirs(os.path.join(self.root, "art"), exist_ok=True)
        os.makedirs(os.path.join(self.config, "demo"), exist_ok=True)
        os.makedirs(os.path.join(self.config, "character_presets"), exist_ok=True)

        self._write(os.path.join(self.root, "Demo Song.wav"), b"audio")
        self._write(os.path.join(self.root, "Demo Song.mp4"), b"video")
        self._write(os.path.join(self.root, "Demo Song.txt"), b"residue")
        self._write(os.path.join(self.root, "无名曲.wav"), b"audio")
        self._write(os.path.join(self.root, "00课程", "course.md"),
                    "Tempo: 999 BPM\n".encode("utf-8"))
        self._write(os.path.join(self.root, "art", "art.md"),
                    "Tempo: 888 BPM\n".encode("utf-8"))
        self._write(
            os.path.join(self.root, "Demo Song.md"),
            ("《Demo Song》\nGLOBAL STYLE\n"
             "Tempo: 100 BPM | Key: C Minor | Genre: Chinese Hip-Hop + Trap EDM\n"
             "Language: Mandarin | Vocal Type: 清亮男声\n"
             "Overall Energy: High\n"
             "[Intro: synth pad]\n[Chorus / Drop 1: EDM trap]\n").encode("utf-8"))
        self._write(os.path.join(self.root, "Demo Song-lyc.md"),
                    "《Demo Song》\n歌词\n".encode("utf-8"))
        self._write(
            os.path.join(self.root, "格莱美-BillieEilish-WILDFLOWER-suno.md"),
            "[Title: WILDFLOWER]\n[Style: 68 BPM, soft rock]\n".encode("utf-8"))

        self.broken = os.path.join(self.root, "missing", "Demo Song.wav")
        self._write(os.path.join(self.config, "demo", "song.json"),
                    json.dumps({"song_id": "demo", "title": "Demo Song"},
                               ensure_ascii=False).encode("utf-8"))
        self._write(os.path.join(self.config, "demo", "suno_style.json"),
                    json.dumps({"bpm": 120, "genre": "pop"}).encode("utf-8"))
        self._write(
            os.path.join(self.config, "_batch_manifest.json"),
            json.dumps({"songs": [{"song_id": "demo", "title": "Demo Song",
                                   "audio_file": self.broken}]},
                       ensure_ascii=False).encode("utf-8"))

    @staticmethod
    def _write(path, data):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)

    def _snapshot(self, root):
        out = {}
        for cur, _dirs, files in os.walk(root):
            for name in files:
                path = os.path.join(cur, name)
                with open(path, "rb") as f:
                    out[os.path.relpath(path, root)] = f.read()
        return out

    def test_classify_extensions(self):
        self.assertEqual(classify_file("a.wav"), "audio")
        self.assertEqual(classify_file("a.mp3"), "audio")
        self.assertEqual(classify_file("a.m4a"), "audio")
        self.assertEqual(classify_file("a.md"), "document")
        self.assertEqual(classify_file("a.mp4"), "video")
        self.assertEqual(classify_file("a.css"), "other")

    def test_counts_and_report_shape(self):
        report = analyze_library(self.root, self.config)
        self.assertEqual(report["schema"], "mv-song-index/v1")
        self.assertEqual(report["version"], 1)
        self.assertEqual(report["counts"]["audio"], 2)
        self.assertEqual(report["counts"]["document"], 5)
        self.assertEqual(report["counts"]["video"], 1)
        self.assertEqual(report["counts"]["other"], 1)
        self.assertGreater(report["counts"]["songs"], 0)
        self.assertEqual(report["problems"], [])

    def test_metadata_and_config_broken_path(self):
        items = analyze_library(self.root, self.config)["items"]
        demo = next(i for i in items if i["song_id"] == "demo")
        self.assertEqual(demo["title"], "Demo Song")
        self.assertEqual(demo["config_status"], "broken_path")
        self.assertEqual(demo["metadata"]["bpm"], 100)
        self.assertIn("Hip-Hop", demo["metadata"]["genre"])
        self.assertEqual(demo["metadata"]["language"], "Mandarin")
        self.assertIn("男声", demo["metadata"]["vocal"])
        self.assertIn("Intro", demo["metadata"]["sections"])
        self.assertIn("Chorus", demo["metadata"]["sections"])
        self.assertEqual(len(demo["broken_paths"]), 1)
        self.assertEqual(demo["broken_paths"][0]["config_key"], "audio_file")
        self.assertEqual(demo["broken_paths"][0]["original_path"], self.broken)
        self.assertIn("Demo Song.wav", demo["broken_paths"][0]["candidate_paths"])
        self.assertIn("Demo Song.wav", demo["candidate_paths"])

    def test_flags_duplicate_and_rights_review(self):
        items = analyze_library(self.root, self.config)["items"]
        demo = next(i for i in items if i["song_id"] == "demo")
        self.assertIn("duplicate_candidate", demo["flags"])
        rights = next(i for i in items
                      if any("BillieEilish" in s["path"] for s in i["sources"]))
        self.assertIn("rights_review", rights["flags"])
        self.assertEqual(rights["config_status"], "unconfigured")

    def test_unconfigured_song_and_excluded_directories(self):
        items = analyze_library(self.root, self.config)["items"]
        plain = next(i for i in items
                     if any(s["path"] == "无名曲.wav" for s in i["sources"]))
        self.assertEqual(plain["config_status"], "unconfigured")
        for item in items:
            self.assertNotEqual(item["song_id"], "character_presets")
            for source in item["sources"]:
                self.assertFalse(source["path"].startswith("00课程/"))
                self.assertFalse(source["path"].startswith("art/"))

    def test_rerun_is_stable_and_read_only(self):
        before_root = self._snapshot(self.root)
        before_config = self._snapshot(self.config)
        first = analyze_library(self.root, self.config)
        second = analyze_library(self.root, self.config)
        for report in (first, second):
            report.pop("generated")
        self.assertEqual(first, second)
        self.assertEqual(before_root, self._snapshot(self.root))
        self.assertEqual(before_config, self._snapshot(self.config))


if __name__ == "__main__":
    unittest.main()

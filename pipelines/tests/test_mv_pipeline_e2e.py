# -*- coding: utf-8 -*-
"""端到端集成测试：真实契约库 → song_analysis → build_selection → selection.json 结构。

链路（全部真实文件，不 import unreal，不 mock）：
  mv_song_analysis.song_analysis_from_suno  生成歌曲分析骨架
  mv_song_analysis.validate_song_analysis   校验骨架（须零错误）
  mv_library_contract.load_library / load_tag_dictionary  加载真实 CSV（Scripts/MV/contract/ 下）
  mv_song_match.build_selection             打分装配出 selection.json 结构

被测模块按文件路径 importlib 加载（与 mv_song_match.main 的方式一致），
避免 tests/contract 空包遮蔽 Scripts/MV/contract 包名。
"""

from __future__ import annotations

import importlib.util
import os
import sys
import time
import unittest

_TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
_MV_ROOT = os.path.dirname(os.path.dirname(_TESTS_DIR))
_CONTRACT_DIR = os.path.join(_MV_ROOT, "contract")


def _load_by_path(name, path):
    if name in sys.modules:  # 防双实例：同进程内已按路径加载过则复用
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


# mv_song_match / mv_song_analysis 内部按 Scripts/MV 作为 import 根
if _MV_ROOT not in sys.path:
    sys.path.insert(0, _MV_ROOT)

analysis_mod = _load_by_path(
    "mv_song_analysis", os.path.join(_MV_ROOT, "pipelines", "song", "mv_song_analysis.py"))
contract_mod = _load_by_path(
    "mv_library_contract", os.path.join(_CONTRACT_DIR, "mv_library_contract.py"))
match_mod = _load_by_path(
    "mv_song_match", os.path.join(_MV_ROOT, "pipelines", "song", "mv_song_match.py"))


def _make_song():
    """指令要求的 Suno 歌词结构 → song_analysis 骨架（bpm=118）。"""
    lyrics = "[Intro]\n[Verse 1]\n[Pre-Chorus]\n[Chorus]\n[Bridge]\n[Chorus]\n[Outro]"
    return analysis_mod.song_analysis_from_suno(
        lyrics, song_id="E2E", bpm=118, wav_path="D:/MV/E2E.wav")


class TestE2EPipeline(unittest.TestCase):
    """真实 CSV 库上的完整链路集成测试。"""

    @classmethod
    def setUpClass(cls):
        cls.tag_dict = contract_mod.load_tag_dictionary(
            os.path.join(_CONTRACT_DIR, "mv_tag_dictionary.csv"))
        cls.rows = contract_mod.load_library(
            os.path.join(_CONTRACT_DIR, "mv_library.csv"))
        lib_errors = contract_mod.validate_library(cls.rows, cls.tag_dict)
        cls.assertTrue(cls, not lib_errors,
                       "真实契约库自身必须通过校验: %s" % lib_errors[:5])
        # 库损坏（dance 全丢）不应被"无候选留空"例外掩盖
        cls.assertTrue(any(r["category"] == "dance" for r in cls.rows),
                       "真实契约库必须至少有 1 行 dance 资产")
        cls.song = _make_song()
        cls.errors = analysis_mod.validate_song_analysis(cls.song)
        cls.selection, cls.notes = match_mod.build_selection(cls.song, cls.rows)

    # ---------- 1. 完整链路 ----------

    def test_song_analysis_passes_validation(self):
        self.assertEqual(
            self.errors, [],
            "song_analysis_from_suno 产物必须零错误通过 validate_song_analysis")

    def test_selection_structure_keys(self):
        for key in ("id", "character", "stage_level", "dance_plan",
                    "shot_plan", "fx_plan", "pp_plan", "light_plan"):
            self.assertIn(key, self.selection)

    # ---------- 2. 内容断言 ----------

    def test_character_and_stage_paths(self):
        self.assertTrue(self.selection["character"], "character 不能为空")
        self.assertTrue(self.selection["stage_level"], "stage_level 不能为空")
        self.assertTrue(self.selection["character"].startswith("/Game/"),
                        "character 须以 /Game/ 开头: %s" % self.selection["character"])
        self.assertTrue(self.selection["stage_level"].startswith("/Game/"),
                        "stage_level 须以 /Game/ 开头: %s" % self.selection["stage_level"])

    def test_dance_plan_play_rate_and_coverage(self):
        plan = self.selection["dance_plan"]
        self.assertTrue(plan, "dance_plan 不能为空")
        for entry in plan:
            rate = entry["play_rate"]
            self.assertTrue(
                match_mod.PLAY_RATE_MIN <= rate <= match_mod.PLAY_RATE_MAX,
                "play_rate 越界 [%.2f, %.2f]: %s" %
                (match_mod.PLAY_RATE_MIN, match_mod.PLAY_RATE_MAX, rate))
            self.assertTrue(entry["anim"].startswith("/Game/"))

        # 段落覆盖：dance_plan 的 (start, end) 区间并集须与 sections 一致；
        # 例外：无候选舞蹈的段落允许留空，但必须在 notes 里留有提示
        section_ranges = {(s["start_bar"], s["end_bar"]) for s in self.song["sections"]}
        covered = {(d["start_bar"], d["end_bar"]) for d in plan}
        missing = section_ranges - covered
        if missing:
            # 个别段落留空：notes 里每段各有对应提示（防止例外语句掩盖全空回归）
            self.assertGreaterEqual(
                len([n for n in self.notes if "没有可用舞蹈" in n]),
                len(missing),
                "dance_plan 未覆盖段落 %s 且 notes 提示不足" % sorted(missing))
        else:
            self.assertEqual(covered, section_ranges,
                             "dance_plan 覆盖了 sections 之外的区间")

    def test_shot_plan_covers_all_sections_without_overlap(self):
        shots = self.selection["shot_plan"]
        self.assertTrue(shots, "shot_plan 不能为空")
        covered_bars = set()
        prev_end = None
        for shot in shots:
            start, end = shot["start_bar"], shot["end_bar"]
            self.assertLessEqual(start, end, "镜头区间非法")
            if prev_end is not None:
                # 实现的切分从不产生相等边界（cur = 上一段 end + 1），收紧为严格大于
                self.assertGreater(start, prev_end,
                                   "相邻镜头重叠: 上一镜 end_bar=%s, 当前 start_bar=%s"
                                   % (prev_end, start))
            prev_end = end
            covered_bars.update(range(start, end + 1))
        for sec in self.song["sections"]:
            self.assertTrue(
                covered_bars.issuperset(range(sec["start_bar"], sec["end_bar"] + 1)),
                "shot_plan 未覆盖段落 %s [%s..%s]"
                % (sec["tag"], sec["start_bar"], sec["end_bar"]))

    def test_pp_and_light_plan_one_entry_per_section(self):
        sections = self.song["sections"]
        self.assertEqual(len(self.selection["pp_plan"]), len(sections),
                         "pp_plan 应每段一个")
        self.assertEqual(len(self.selection["light_plan"]), len(sections),
                         "light_plan 应每段一个")
        for name, plan in (("pp_plan", self.selection["pp_plan"]),
                           ("light_plan", self.selection["light_plan"])):
            for sec, entry in zip(sections, plan):
                self.assertEqual((entry["start_bar"], entry["end_bar"]),
                                 (sec["start_bar"], sec["end_bar"]),
                                 "%s 与 sections 顺序/区间不一致" % name)
                self.assertTrue(entry["preset"].startswith("/Game/"))

    # ---------- 3. id 一致性 ----------

    def test_id_consistency(self):
        self.assertEqual(self.selection["id"], "E2E")
        self.assertEqual(self.song["id"], "E2E")


class TestE2EPerfSmoke(unittest.TestCase):
    """性能冒烟：200 段 sections + 真实库，build_selection 5 秒内完成。"""

    def test_build_selection_200_sections_within_5s(self):
        song = _make_song()
        big_sections = []
        cursor = 0
        for i in range(200):
            tag = ["Intro", "Verse", "PreChorus", "Chorus", "Bridge", "Outro"][i % 6]
            bars = analysis_mod.SECTION_DEFAULTS[tag][0]
            big_sections.append({"tag": tag, "start_bar": cursor + 1,
                                 "end_bar": cursor + bars, "energy": 2, "mood": ""})
            cursor += bars
        song["sections"] = big_sections
        self.assertFalse(analysis_mod.validate_song_analysis(song))

        rows = contract_mod.load_library(os.path.join(_CONTRACT_DIR, "mv_library.csv"))
        start = time.monotonic()
        selection, _notes = match_mod.build_selection(song, rows)
        elapsed = time.monotonic() - start
        self.assertEqual(selection["id"], "E2E")
        self.assertLess(elapsed, 5.0,
                        "200 段 build_selection 耗时 %.3fs，超过 5s 预算" % elapsed)


if __name__ == "__main__":
    unittest.main(verbosity=2)

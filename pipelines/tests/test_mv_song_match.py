# -*- coding: utf-8 -*-
"""mv_song_match 纯函数单测：打分 / 淘汰 / 切分规则（不依赖资产库文件）。"""

import copy
import os
import sys
import types
import unittest
from unittest import mock

# discover 会把 tests 目录插到 sys.path 前部，tests/contract 包会遮蔽 MV 的 contract，
# 因此必须先把 Scripts/MV 插到最前再 import
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import mv_match  # noqa: E402
from pipelines.song import mv_song_match as sm  # noqa: E402
from contract.match_policy import load_policy  # noqa: E402


def char_row(asset_id, gender=None, genre=None, mood=None):
    tags = {}
    if gender:
        tags["gender"] = gender
    if genre:
        tags["genre"] = genre
    if mood:
        tags["mood"] = mood
    return {"asset_id": asset_id, "category": "character", "path": "/Game/C/" + asset_id,
            "tags": tags}


def dance_row(asset_id, native_bpm, energy=3, genre=None):
    tags = {"energy": energy}
    if genre:
        tags["genre"] = genre
    return {"asset_id": asset_id, "category": "dance", "path": "/Game/D/" + asset_id,
            "native_bpm": native_bpm, "tags": tags}


class TestBestPlayRate(unittest.TestCase):
    def test_exact_match(self):
        self.assertEqual(sm._best_play_rate(120, 120), 1.0)

    def test_half_speed(self):
        # r=2.0，候选 [2.0, 1.0, 4.0]，离 1.0 最近的是半速 1.0
        self.assertEqual(sm._best_play_rate(120, 60), 1.0)

    def test_out_of_range_eliminated(self):
        # r=120/170≈0.706，候选 [0.706, 0.353, 1.412] 全部越界 → None
        self.assertIsNone(sm._best_play_rate(120, 170))

    def test_bad_native_bpm(self):
        self.assertIsNone(sm._best_play_rate(120, 0))
        self.assertIsNone(sm._best_play_rate(120, None))
        self.assertIsNone(sm._best_play_rate(120, -5))


class TestChunks(unittest.TestCase):
    def test_exact_division(self):
        self.assertEqual(sm._chunks(1, 4, [4, 2]), [(1, 4)])

    def test_tail_clamped(self):
        # 剩 5 小节按 [4,2] 切 → [4,1]
        self.assertEqual(sm._chunks(1, 5, [4, 2]), [(1, 4), (5, 5)])

    def test_cycle(self):
        self.assertEqual(sm._chunks(1, 10, [4, 2]),
                         [(1, 4), (5, 6), (7, 10)])

    def test_empty(self):
        self.assertEqual(sm._chunks(5, 4, [4, 2]), [])


class TestPickCharacter(unittest.TestCase):
    def setUp(self):
        self.song = {"style": {"genre": "pop", "vocal": "female vocal",
                               "mood": ["upbeat"]}}

    def test_gender_hard_filter(self):
        rows = [char_row("C_F", gender="female", genre="pop"),
                char_row("C_M", gender="male", genre="pop")]
        best, _ = sm._pick_character(self.song, rows)
        self.assertEqual(best["asset_id"], "C_F")

    def test_gender_filter_all_eliminated(self):
        rows = [char_row("C_M", gender="male", genre="pop")]
        best, _ = sm._pick_character(self.song, rows)
        self.assertIsNone(best)

    def test_genre_and_mood_scoring(self):
        # 低 genre 命中但 mood 命中 vs 高 genre 命中：genre 权重更高
        rows = [char_row("C_A", gender="female", genre="rock", mood="upbeat"),
                char_row("C_B", gender="female", genre="pop")]
        best, score = sm._pick_character(self.song, rows)
        self.assertEqual(best["asset_id"], "C_B")
        self.assertEqual(score, 3)  # 仅 genre 命中 ×3

    def test_zero_hit_fallback(self):
        # 全部零命中也必须选出（兜底，不空窗）
        rows = [char_row("C_F", gender="female", genre="rock")]
        best, score = sm._pick_character(self.song, rows)
        self.assertEqual(best["asset_id"], "C_F")
        self.assertEqual(score, 0)


class TestPickDances(unittest.TestCase):
    def _song(self, sections):
        return {"bpm": 120, "style": {"genre": "pop"}, "sections": sections}

    def test_play_rate_elimination(self):
        song = self._song([{"tag": "Verse", "energy": 3, "start_bar": 1, "end_bar": 4}])
        rows = [dance_row("D_SLOW", 170),   # 倍率越界 → 淘汰
                dance_row("D_ZERO", 0),     # native_bpm 无效 → 淘汰
                dance_row("D_OK", 120, genre="pop")]
        plans = sm._pick_dances(song, rows)
        self.assertEqual(plans[0][1]["asset_id"], "D_OK")

    def test_recent_4_no_repeat(self):
        # 2 条等价候选：第 1 段选 A，第 2 段硬过滤 A 选 B，第 3 段过滤后无候选 → 兜底回退 A
        song = self._song([{"tag": "Verse", "energy": 3, "start_bar": i * 4 + 1,
                            "end_bar": i * 4 + 4} for i in range(3)])
        rows = [dance_row("D_A", 120), dance_row("D_B", 120)]
        plans = sm._pick_dances(song, rows)
        picked = [p[1]["asset_id"] for p in plans]
        self.assertEqual(picked, ["D_A", "D_B", "D_A"])

    def test_no_candidate_yields_none(self):
        song = self._song([{"tag": "Verse", "energy": 3, "start_bar": 1, "end_bar": 4}])
        plans = sm._pick_dances(song, [dance_row("D_X", 170)])
        self.assertEqual(plans, [(song["sections"][0], None, None)])


class TestPickShots(unittest.TestCase):
    def test_chorus_rotation(self):
        song = {"sections": [{"tag": "Chorus", "start_bar": 1, "end_bar": 4}]}
        shots = sm._pick_shots(song)
        # sizes [2,1] → (1,2),(3,3),(4,4)；机位 Close → RAIL_Orbit → Low 轮换
        self.assertEqual([(s["cam_tag"], s["start_bar"], s["end_bar"]) for s in shots],
                         [("Close", 1, 2), ("RAIL_Orbit", 3, 3), ("Low", 4, 4)])

    def test_bridge_picks_unused(self):
        song = {"sections": [
            {"tag": "Verse", "start_bar": 1, "end_bar": 4},      # Medium（sizes[4,2] 一刀）
            {"tag": "Bridge", "start_bar": 5, "end_bar": 8},     # 2 段，选未用机位
        ]}
        shots = sm._pick_shots(song)
        self.assertEqual(shots[0]["cam_tag"], "Medium")
        bridge_cams = [s["cam_tag"] for s in shots[1:]]
        # Bridge 每段从未用过的机位里取池中第一个
        self.assertEqual(bridge_cams, ["Wide", "Close"])
        self.assertEqual(len(set(bridge_cams)), len(bridge_cams))

    def test_unknown_tag_uses_verse_rule(self):
        song = {"sections": [{"tag": "Breakdown", "start_bar": 1, "end_bar": 4}]}
        shots = sm._pick_shots(song)
        self.assertEqual([(s["cam_tag"], s["start_bar"], s["end_bar"]) for s in shots],
                         [("Medium", 1, 4)])


class TestPickStage(unittest.TestCase):
    def test_genre_and_mood_scoring(self):
        song = {"style": {"genre": "synthwave", "mood": ["night"]}}
        rows = [{"asset_id": "S_N", "category": "stage",
                 "tags": {"genre": "synthwave", "mood": "night"}},
                {"asset_id": "S_R", "category": "stage",
                 "tags": {"genre": "rock", "mood": "night"}}]
        best, score = sm._pick_stage(song, rows)
        self.assertEqual(best["asset_id"], "S_N")
        self.assertEqual(score, 5)  # genre×3 + mood×2


def _fx_row(asset_id, energy, section=None):
    tags = {"energy": energy}
    if section:
        tags["section"] = section
    return {"asset_id": asset_id, "category": "fx", "path": "/Game/F/" + asset_id, "tags": tags}


def _pp_row(asset_id, mood=None):
    return {"asset_id": asset_id, "category": "pp", "path": "/Game/P/" + asset_id,
            "tags": {"mood": mood} if mood else {}}


def _light_row(asset_id, energy, mood=None):
    tags = {"energy": energy}
    if mood:
        tags["mood"] = mood
    return {"asset_id": asset_id, "category": "light", "path": "/Game/L/" + asset_id, "tags": tags}


class TestPickFxPpLights(unittest.TestCase):
    def test_fx_hard_energy_filter_and_top2(self):
        song = {"style": {"mood": []}, "sections": [
            {"tag": "Drop", "start_bar": 1, "end_bar": 4, "energy": 5}]}
        rows = [_fx_row("F_E5", 5, "Drop"), _fx_row("F_E2", 2, "Drop"),
                _fx_row("F_E4", 4, "Drop")]  # 2 条候选 → 恰好 top-2
        plan = sm._pick_fx(song, rows)
        picked = [r["asset_id"] for r, _ in plan[0][1]]
        self.assertEqual(sorted(picked), ["F_E4", "F_E5"])

    def test_pp_chorus_switches_away(self):
        song = {"style": {"mood": []}, "sections": [
            {"tag": "Verse", "start_bar": 1, "end_bar": 4},
            {"tag": "Chorus", "start_bar": 5, "end_bar": 8}]}
        rows = [_pp_row("PP_A"), _pp_row("PP_B")]
        plan = sm._pick_pp(song, rows)
        picked = [row["asset_id"] for _, row in plan]
        self.assertEqual(picked[0], "PP_A")
        self.assertEqual(picked[1], "PP_B")  # Chorus -5 罚分强制换新

    def test_pp_empty_library_raises(self):
        song = {"style": {"mood": []}, "sections": [{"tag": "Verse", "start_bar": 1, "end_bar": 4}]}
        with self.assertRaises(ValueError):
            sm._pick_pp(song, [])

    def test_light_scoring_and_empty_raises(self):
        song = {"style": {"mood": []}, "sections": [{"tag": "Verse", "start_bar": 1, "end_bar": 4, "energy": 3}]}
        best = sm._pick_lights(song, [_light_row("L_W", 2), _light_row("L_G", 3)])
        self.assertEqual(best[0][1]["asset_id"], "L_G")  # energy 差 0 胜过差 1
        with self.assertRaises(ValueError):
            sm._pick_lights(song, [])


class TestBuildSelection(unittest.TestCase):
    def _song(self):
        return {"id": "T1", "wav_path": "w", "bpm": 120, "first_downbeat_sec": 0,
                "beats_per_bar": 4,
                "style": {"genre": "pop", "mood": ["night"], "vocal": "female", "instruments": []},
                "sections": [{"tag": "Chorus", "start_bar": 1, "end_bar": 4, "energy": 4, "mood": ""}]}

    def _rows(self):
        return [char_row("C_F", gender="female", genre="pop"),
                {"asset_id": "S_N", "category": "stage", "path": "/Game/S", "tags": {"mood": "night"}},
                dance_row("D_OK", 120),
                _fx_row("F_S", 5, "Chorus"), _pp_row("PP_A"),
                _light_row("L_W", 4)]

    def test_build_selection_happy_path(self):
        sel, notes = sm.build_selection(self._song(), self._rows())
        self.assertEqual(sel["character"], "/Game/C/C_F")
        self.assertEqual(len(sel["dance_plan"]), 1)

    def test_validation_failure_raises(self):
        bad = self._song()
        bad["bpm"] = 0
        with self.assertRaises(ValueError):
            sm.build_selection(bad, self._rows())

    def test_zero_hit_notes(self):
        song = self._song()
        song["style"]["genre"] = "folk"  # 库里无 folk → 零命中兜底
        sel, notes = sm.build_selection(song, self._rows())
        self.assertTrue(any("零命中" in n for n in notes), notes)


class TestPolicyDrivenMatching(unittest.TestCase):
    def _song(self, genre="pop", mood="night"):
        return {"style": {"genre": genre, "mood": [mood], "vocal": "female"}}

    def _policy(self, **weight_overrides):
        policy = copy.deepcopy(load_policy())
        for key, value in weight_overrides.items():
            policy["weights"][key] = value
        return policy

    def test_weight_change_flips_character_choice(self):
        rows = [char_row("C_G", gender="female", genre="pop"),
                char_row("C_M", gender="female", mood="night")]
        base, base_score = sm._pick_character(self._song(), rows)
        self.assertEqual(base["asset_id"], "C_G")
        self.assertEqual(base_score, 3)

        flipped, flipped_score = sm._pick_character(
            self._song(), rows, policy=self._policy(genre=1, mood=5))
        self.assertEqual(flipped["asset_id"], "C_M")
        self.assertEqual(flipped_score, 5)

    def test_zero_score_falls_back_to_policy_default_with_trace(self):
        policy = self._policy()
        policy["defaults"]["character"] = "/Game/C/D_DEFAULT"
        rows = [char_row("C_A", gender="female", genre="rock"),
                {"asset_id": "D_DEFAULT", "category": "character",
                 "path": "/Game/C/D_DEFAULT", "tags": {"gender": "female"}}]
        trace = []
        best, score = sm._pick_character(
            self._song(), rows, policy=policy, trace=trace)
        self.assertEqual(best["path"], "/Game/C/D_DEFAULT")
        self.assertEqual(score, 0)
        self.assertTrue(trace)
        self.assertTrue(trace[-1]["fallback"])

    def test_selection_key_set_is_unchanged(self):
        song = {"id": "T1", "wav_path": "w", "bpm": 120, "first_downbeat_sec": 0,
                "beats_per_bar": 4,
                "style": {"genre": "pop", "mood": ["night"], "vocal": "female",
                          "instruments": []},
                "sections": [{"tag": "Verse", "start_bar": 1, "end_bar": 4,
                              "energy": 3, "mood": ""}]}
        rows = [char_row("C_F", gender="female", genre="pop"),
                {"asset_id": "S_N", "category": "stage", "path": "/Game/S/N",
                 "tags": {"genre": "pop"}}, dance_row("D_OK", 120),
                _fx_row("F_S", 3, "Verse"), _pp_row("PP_A"), _light_row("L_W", 3)]
        selection, _notes = sm.build_selection(song, rows)
        self.assertEqual(set(selection), {
            "id", "character", "stage_level", "dance_plan", "shot_plan",
            "fx_plan", "pp_plan", "light_plan"})

    def test_both_entry_points_share_policy_scoring(self):
        manifest = {"categories": {"fx": [
            {"name": "A", "asset": "/Game/F/A", "tags": {
                "genres": ["pop"], "moods": [], "energy": [1, 3]}},
            {"name": "B", "asset": "/Game/F/B", "tags": {
                "genres": [], "moods": ["night"], "energy": [1, 3]}},
        ]}}
        analysis = {"style": {"genre": "pop", "mood": ["night"]},
                    "sections": [{"energy": 2}]}
        policy = self._policy(genre=1, mood=5)

        with mock.patch.dict(sys.modules, {"unreal": types.ModuleType("unreal")}):
            import tools.compose_mv_stage as compose
        picked = compose.pick_category("fx", manifest, analysis, policy)
        expected = mv_match.pick_top(manifest["categories"]["fx"], analysis,
                                     k=1, policy=policy)
        self.assertEqual(picked[0][0]["name"], expected[0][0]["name"])
        self.assertEqual(picked[0][1], expected[0][1])
        self.assertEqual(picked[0][0]["name"], "B")

        with open(os.path.join(_MV_PATH, "tools",
                               "compose_mv_stage.py"), encoding="utf-8") as f:
            compose_source = f.read()
        self.assertNotIn('manifest.get("weights")', compose_source)
        with open(os.path.join(_MV_PATH, "pipelines", "song",
                               "mv_song_match.py"), encoding="utf-8") as f:
            pipeline_source = f.read()
        self.assertIn("load_policy", pipeline_source)
        self.assertNotIn("PLAY_RATE_MIN, PLAY_RATE_MAX = 0.85, 1.15",
                         pipeline_source)


_MV_PATH = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


if __name__ == "__main__":
    unittest.main()

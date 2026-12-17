# -*- coding: utf-8 -*-
"""解析层新格式（parse_contract）校验/归一/stage_parse 单测（纯 Python，不启动 UE）。"""
import copy
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
MV = os.path.dirname(os.path.dirname(HERE))
if MV not in sys.path:
    sys.path.insert(0, MV)

from contract import drama_front, run_manifest
from contract.episode_checks import validate_episode
from workflow.drama import front_chain, shuohao_adapter

EXAMPLES = os.path.join(MV, "workflow", "drama", "parse_contract", "examples")
NAMES = ("outline", "characters", "art_style", "script_raw",
         "script_normalized", "storyboard")


def _load_examples():
    """六格式示例作为可信基线（校验器本身已由 validate_parse_contract 自检）。"""
    doc = {}
    for name in NAMES:
        with open(os.path.join(EXAMPLES, name + ".example.json"),
                  encoding="utf-8") as f:
            doc[name] = json.load(f)
    return doc


class ExampleBaselineTest(unittest.TestCase):
    """示例集必须各自通过新格式校验，且无告警。"""

    def setUp(self):
        self.doc = _load_examples()

    def test_outline(self):
        self.assertEqual(drama_front.validate_outline(self.doc["outline"]),
                         ([], []))

    def test_characters(self):
        self.assertEqual(drama_front.validate_characters(self.doc["characters"]),
                         ([], []))

    def test_art_style(self):
        self.assertEqual(drama_front.validate_art_style(self.doc["art_style"]),
                         ([], []))

    def test_storyboard(self):
        self.assertEqual(drama_front.validate_storyboard(self.doc["storyboard"]),
                         ([], []))

    def test_bible_from_example_parts(self):
        bible = drama_front.bible_from_parts(
            self.doc["characters"], self.doc["art_style"])
        self.assertEqual(drama_front.validate_bible(bible), ([], []))


class OutlineValidationTest(unittest.TestCase):
    def setUp(self):
        self.doc = _load_examples()["outline"]

    def test_ep_not_contiguous_fails(self):
        doc = copy.deepcopy(self.doc)
        ep = copy.deepcopy(doc["episodes"][0])
        ep["ep"] = 3
        doc["episodes"].append(ep)
        errors, _ = drama_front.validate_outline(doc)
        self.assertTrue(any("连续编号" in e for e in errors))

    def test_non_positive_target_seconds_fails(self):
        doc = copy.deepcopy(self.doc)
        doc["episodes"][0]["target_seconds"] = -1
        errors, _ = drama_front.validate_outline(doc)
        self.assertTrue(any("target_seconds 须 >0" in e for e in errors))

    def test_illegal_char_id_fails(self):
        doc = copy.deepcopy(self.doc)
        doc["characters_plan"][0]["char_id"] = "保安甲"
        errors, _ = drama_front.validate_outline(doc)
        self.assertTrue(any("char_id 非法" in e for e in errors))

    def test_missing_payoff_table_warns(self):
        doc = copy.deepcopy(self.doc)
        doc.pop("payoff_table")
        _, warnings = drama_front.validate_outline(doc)
        self.assertTrue(any("payoff_table" in w for w in warnings))

    def test_short_source_hash_warns(self):
        doc = copy.deepcopy(self.doc)
        doc["source"]["source_hash"] = "abc"
        _, warnings = drama_front.validate_outline(doc)
        self.assertTrue(any("source_hash 非 64 位" in w for w in warnings))

    def test_non_dict_root_fails(self):
        errors, warnings = drama_front.validate_outline([])
        self.assertEqual(warnings, [])
        self.assertTrue(any("JSON 对象" in e for e in errors))


class CharactersValidationTest(unittest.TestCase):
    def setUp(self):
        self.doc = _load_examples()["characters"]

    def test_duplicate_id_fails(self):
        doc = copy.deepcopy(self.doc)
        doc["characters"].append(copy.deepcopy(doc["characters"][0]))
        errors, _ = drama_front.validate_characters(doc)
        self.assertTrue(any("重复" in e for e in errors))

    def test_missing_arc_stage_fails(self):
        doc = copy.deepcopy(self.doc)
        doc["characters"][0]["arc"].pop("price")
        errors, _ = drama_front.validate_characters(doc)
        self.assertTrue(any("弧光缺阶段: price" in e for e in errors))

    def test_missing_consistency_anchors_fails(self):
        doc = copy.deepcopy(self.doc)
        doc["characters"][0]["consistency_anchors"] = []
        errors, _ = drama_front.validate_characters(doc)
        self.assertTrue(any("一致性锚点" in e for e in errors))

    def test_no_tts_voice_warns(self):
        doc = copy.deepcopy(self.doc)
        doc["characters"][0]["voice"].pop("tts_voice_id")
        _, warnings = drama_front.validate_characters(doc)
        self.assertTrue(any("tts_voice_id" in w for w in warnings))


class ArtStyleValidationTest(unittest.TestCase):
    def setUp(self):
        self.doc = _load_examples()["art_style"]

    def test_invariants_below_five_fails(self):
        doc = copy.deepcopy(self.doc)
        doc["invariants"] = doc["invariants"][:4]
        errors, _ = drama_front.validate_art_style(doc)
        self.assertTrue(any("≥5" in e for e in errors))

    def test_style_card_missing_palette_fails(self):
        doc = copy.deepcopy(self.doc)
        doc["style_card"].pop("palette")
        errors, _ = drama_front.validate_art_style(doc)
        self.assertTrue(any("genre 与 palette" in e for e in errors))

    def test_duplicate_set_id_fails(self):
        doc = copy.deepcopy(self.doc)
        doc["scenes"].append(copy.deepcopy(doc["scenes"][0]))
        errors, _ = drama_front.validate_art_style(doc)
        self.assertTrue(any("set_id 重复" in e for e in errors))

    def test_missing_anchors_fails(self):
        doc = copy.deepcopy(self.doc)
        doc["scenes"][0]["anchors"] = []
        errors, _ = drama_front.validate_art_style(doc)
        self.assertTrue(any("缺 anchors" in e for e in errors))

    def test_single_state_variant_warns(self):
        doc = copy.deepcopy(self.doc)
        doc["props"][0]["state_variants"] = ["捡起"]
        _, warnings = drama_front.validate_art_style(doc)
        self.assertTrue(any("只有 1 个状态" in w for w in warnings))


class StoryboardValidationTest(unittest.TestCase):
    def setUp(self):
        self.doc = _load_examples()["storyboard"]

    def test_zero_seconds_fails(self):
        doc = copy.deepcopy(self.doc)
        doc["episodes"][0]["segments"][0]["cuts"][0]["seconds"] = 0
        errors, _ = drama_front.validate_storyboard(doc)
        self.assertTrue(any("cut.seconds 须 >0" in e for e in errors))

    def test_illegal_size_fails(self):
        doc = copy.deepcopy(self.doc)
        doc["episodes"][0]["segments"][0]["cuts"][0]["size"] = "huge"
        errors, _ = drama_front.validate_storyboard(doc)
        self.assertTrue(any("cut.size 非法" in e for e in errors))

    def test_unknown_camera_warns(self):
        doc = copy.deepcopy(self.doc)
        doc["episodes"][0]["segments"][0]["cuts"][0]["camera"] = "Crane Shot"
        errors, warnings = drama_front.validate_storyboard(doc)
        self.assertEqual(errors, [])
        self.assertTrue(any("不在 H3 词表" in w for w in warnings))

    def test_segment_over_15s_warns(self):
        doc = copy.deepcopy(self.doc)
        doc["episodes"][0]["segments"][0]["cuts"][0]["seconds"] = 20
        errors, warnings = drama_front.validate_storyboard(doc)
        self.assertEqual(errors, [])
        self.assertTrue(any(">15s" in w for w in warnings))

    def test_missing_segment_id_fails(self):
        doc = copy.deepcopy(self.doc)
        doc["episodes"][0]["segments"][0].pop("id")
        errors, _ = drama_front.validate_storyboard(doc)
        self.assertTrue(any("segment 缺 id" in e for e in errors))


class BibleFromPartsTest(unittest.TestCase):
    def setUp(self):
        self.doc = _load_examples()

    def test_composes_expected_shape(self):
        bible = drama_front.bible_from_parts(
            self.doc["characters"], self.doc["art_style"])
        self.assertEqual(bible["title"], "最后一班电梯")
        self.assertEqual(bible["characters"], self.doc["characters"]["characters"])
        self.assertEqual(bible["invariants"], self.doc["art_style"]["invariants"])
        self.assertEqual(bible["style_card"], self.doc["art_style"]["style_card"])

    def test_title_override(self):
        bible = drama_front.bible_from_parts(
            self.doc["characters"], self.doc["art_style"], title="片名覆盖")
        self.assertEqual(bible["title"], "片名覆盖")

    def test_does_not_mutate_inputs(self):
        chars = copy.deepcopy(self.doc["characters"])
        art = copy.deepcopy(self.doc["art_style"])
        drama_front.bible_from_parts(chars, art)
        self.assertEqual(chars, self.doc["characters"])
        self.assertEqual(art, self.doc["art_style"])


class CrossValidateTest(unittest.TestCase):
    def setUp(self):
        self.doc = _load_examples()

    def _cross(self):
        d = self.doc
        return drama_front.cross_validate_parsed(
            d["outline"], d["characters"], d["art_style"],
            d["script_raw"], d["storyboard"])

    def test_examples_only_warn_about_missing_rights_ref(self):
        errors, warnings = self._cross()
        self.assertEqual(errors, [])
        self.assertEqual(len(warnings), 1)
        self.assertIn("rights_ref", warnings[0])

    def test_unknown_outline_character_fails(self):
        self.doc["outline"]["characters_plan"][0]["char_id"] = "C99"
        errors, _ = self._cross()
        self.assertTrue(any("outline 引用未定义角色: C99" in e for e in errors))

    def test_drop_action_character_exempt(self):
        cp = self.doc["outline"]["characters_plan"][0]
        cp["char_id"] = "C99"
        cp["action"] = "drop"
        errors, _ = self._cross()
        self.assertFalse(any("C99" in e for e in errors))

    def test_vo_speaker_exempt(self):
        scene = self.doc["script_raw"]["episodes"][0]["scenes"][0]
        scene["flow"].append({"speaker": "VO", "line": "画外音豁免"})
        errors, _ = self._cross()
        self.assertEqual(errors, [])

    def test_unknown_script_character_fails(self):
        self.doc["script_raw"]["episodes"][0]["scenes"][0]["characters"] = ["C99"]
        errors, _ = self._cross()
        self.assertTrue(any("script 引用未定义角色: C99" in e for e in errors))

    def test_unknown_set_fails(self):
        seg = self.doc["storyboard"]["episodes"][0]["segments"][0]
        seg["set"] = "SET_NOPE"
        errors, _ = self._cross()
        self.assertTrue(any("storyboard 引用未定义场景: SET_NOPE" in e for e in errors))

    def test_episode_mismatch_fails(self):
        self.doc["script_raw"]["episodes"][0]["ep"] = 2
        errors, _ = self._cross()
        self.assertTrue(any("script ep2 不在 outline 分集表" in e for e in errors))

    def test_source_mismatch_fails(self):
        self.doc["storyboard"]["source"] = "另一部剧"
        errors, _ = self._cross()
        self.assertTrue(any("source 不一致" in e for e in errors))


class AdaptStoryboardPassThroughTest(unittest.TestCase):
    """新格式透传字段：set.asset / dialogue_ref / 出镜标签。"""

    def setUp(self):
        self.storyboard = _load_examples()["storyboard"]

    def test_set_and_dialogue_ref_pass_through(self):
        shots, warnings = shuohao_adapter.adapt_storyboard(self.storyboard, fps=30)
        self.assertEqual(warnings, [])
        self.assertEqual(shots[0]["set"], {"asset": "SET_ELEVATOR"})
        self.assertEqual(shots[0]["dialogue_ref"], "D_S01_002")
        self.assertEqual(shots[2]["dialogue_ref"], "D_S02_002")
        self.assertNotIn("dialogue_ref", shots[1])

    def test_on_screen_characters_in_label(self):
        shots, _ = shuohao_adapter.adapt_storyboard(self.storyboard, fps=30)
        self.assertIn("出镜:C01", shots[0]["label"])

    def test_build_episode_still_passes_schema(self):
        doc = _load_examples()
        ep, errors = shuohao_adapter.build_episode(
            doc["storyboard"], script_json=doc["script_raw"], fps=30)
        self.assertEqual(errors, [])
        self.assertEqual(validate_episode(ep), ([], []))
        self.assertEqual(ep["shots"][0]["set"], {"asset": "SET_ELEVATOR"})


class StageParseTest(unittest.TestCase):
    def test_end_to_end_from_examples(self):
        with tempfile.TemporaryDirectory() as td:
            ep_path, ep, report = front_chain.stage_parse(EXAMPLES, td)
            self.assertEqual(os.path.basename(ep_path), "episode_front.json")
            self.assertTrue(os.path.isfile(ep_path))
            self.assertTrue(os.path.isfile(os.path.join(td, "parse_report.json")))
            self.assertEqual(len(ep["shots"]), 3)
            self.assertEqual(validate_episode(ep), ([], []))
            for name in ("outline", "characters", "art_style", "storyboard",
                         "script", "cross_refs"):
                self.assertIn(name, report["checks"])
                self.assertEqual(report["checks"][name]["errors"], [])
            self.assertTrue(any("rights_ref" in w for w in report["warnings"]))

    def test_missing_artifact_raises(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(ValueError) as ctx:
                front_chain.stage_parse(td, td)
            self.assertIn("解析层缺产物", str(ctx.exception))

    def test_two_script_views_must_match(self):
        with tempfile.TemporaryDirectory() as td:
            parse_dir = os.path.join(td, "parse")
            shutil.copytree(EXAMPLES, parse_dir)
            path = os.path.join(parse_dir, "script_normalized.example.json")
            with open(path, encoding="utf-8") as f:
                doc = json.load(f)
            doc["scenes"][0]["goal"] = "被篡改的视图"
            with open(path, "w", encoding="utf-8") as f:
                json.dump(doc, f, ensure_ascii=False)
            with self.assertRaises(ValueError) as ctx:
                front_chain.stage_parse(parse_dir, os.path.join(td, "run"))
            self.assertIn("两视图须同步", str(ctx.exception))


class ParseTrackArtifactsTest(unittest.TestCase):
    def test_archives_six_sources_and_emits_valid_manifest(self):
        with tempfile.TemporaryDirectory() as td:
            ep_path, ep, report = front_chain.stage_parse(EXAMPLES, td)
            expected = [name + ".json" for name in NAMES]
            self.assertEqual(report["archived"], expected)
            for name in NAMES:
                source = next(
                    os.path.join(EXAMPLES, filename)
                    for filename in (name + ".json", name + ".example.json")
                    if os.path.isfile(os.path.join(EXAMPLES, filename)))
                archived = os.path.join(td, name + ".json")
                with open(source, "rb") as src, open(archived, "rb") as dst:
                    self.assertEqual(src.read(), dst.read(), name)

            fp = drama_front.normalize_fingerprint(ep)
            with open(os.path.join(td, "episode_front.fingerprint"),
                      encoding="utf-8") as f:
                self.assertEqual(json.load(f), {"sha256": fp})
            with open(ep_path, encoding="utf-8") as f:
                self.assertEqual(drama_front.normalize_fingerprint(json.load(f)), fp)

            rows = run_manifest.load_manifest(td)
            self.assertEqual(len(rows), 1)
            row = rows[0]
            self.assertEqual(row["stage"], "parse")
            self.assertEqual(row["hash"], fp)
            self.assertEqual(row["parent_hash"], "")
            self.assertEqual(
                report["manifest"],
                {"stage": row["stage"], "hash": row["hash"],
                 "hash8": row["hash8"], "ir_path": row["ir_path"]})
            ir_path = os.path.join(td, row["ir_path"])
            self.assertTrue(os.path.isfile(ir_path))
            self.assertEqual(run_manifest.verify_chain(td), [])

    def test_rerun_links_parent_and_keeps_manifest_valid(self):
        with tempfile.TemporaryDirectory() as td:
            front_chain.stage_parse(EXAMPLES, td)
            front_chain.stage_parse(EXAMPLES, td)
            rows = run_manifest.load_manifest(td)
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[1]["parent_hash"], rows[0]["hash"])
            self.assertEqual(run_manifest.verify_chain(td), [])

    def test_parse_refuses_legacy_track_run_without_archiving(self):
        with tempfile.TemporaryDirectory() as td:
            run_dir = os.path.join(td, "mixed")
            run_manifest.emit("rights", {"source_name": "old"}, run_dir)
            with self.assertRaisesRegex(ValueError, "禁止混入 parse"):
                front_chain.stage_parse(EXAMPLES, run_dir)
            self.assertFalse(os.path.exists(os.path.join(run_dir, "outline.json")))
            self.assertFalse(os.path.exists(
                os.path.join(run_dir, "episode_front.json")))
            self.assertEqual(len(run_manifest.load_manifest(run_dir)), 1)

    def test_legacy_shots_refuses_parse_run_and_preserves_episode(self):
        with tempfile.TemporaryDirectory() as td:
            ep_path, _, _ = front_chain.stage_parse(EXAMPLES, td)
            with open(ep_path, "rb") as f:
                before = f.read()
            with self.assertRaisesRegex(ValueError, "禁止混入旧轨"):
                front_chain.stage_shots(td, {})
            with open(ep_path, "rb") as f:
                self.assertEqual(f.read(), before)
            self.assertEqual(len(run_manifest.load_manifest(td)), 1)
            self.assertEqual(run_manifest.verify_chain(td), [])


class FrontChainMainRoutingTest(unittest.TestCase):
    def test_all_with_parse_dir_routes_to_parse_track_and_nested_run_id(self):
        with tempfile.TemporaryDirectory() as td:
            mv_root = os.path.join(td, "MV")
            output = io.StringIO()
            with mock.patch.object(front_chain, "_MV", mv_root), \
                    redirect_stdout(output):
                code = front_chain.main(
                    ["all", "--parse-dir", EXAMPLES,
                     "--run-id", "nested/run-1"])
            self.assertEqual(code, 0)
            self.assertIn("路由: 新轨 parse", output.getvalue())
            run_dir = os.path.join(mv_root, "pipelines", "runs", "nested", "run-1")
            self.assertTrue(os.path.isfile(
                os.path.join(run_dir, "episode_front.json")))
            self.assertEqual(len(run_manifest.load_manifest(run_dir)), 1)
            self.assertEqual(run_manifest.verify_chain(run_dir), [])

    def test_all_with_only_novel_stays_off_parse_track(self):
        with tempfile.TemporaryDirectory() as td:
            mv_root = os.path.join(td, "MV")
            output = io.StringIO()
            with mock.patch.object(front_chain, "_MV", mv_root), \
                    redirect_stdout(output):
                code = front_chain.main(
                    ["all", "--in", "novel.txt", "--run-id", "legacy-demo"])
            self.assertEqual(code, 0)
            self.assertNotIn("路由: 新轨 parse", output.getvalue())
            run_dir = os.path.join(mv_root, "pipelines", "runs", "legacy-demo")
            self.assertTrue(os.path.isdir(run_dir))
            self.assertFalse(os.path.exists(
                os.path.join(run_dir, "episode_front.json")))
            self.assertEqual(run_manifest.load_manifest(run_dir), [])


if __name__ == "__main__":
    unittest.main()

# -*- coding: utf-8 -*-
"""episode 契约校验与解释器校验分支的 mock 单测（不 import unreal）。

覆盖 015 特性 FR-007：合法/违例契约矩阵（越界 frame、非法 type、
双写位移、shot_id 断链、资产缺失、骨架不匹配）。
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MV = os.path.dirname(os.path.dirname(HERE))
if MV not in sys.path:
    sys.path.insert(0, MV)

from contract.episode_checks import validate_episode
from ue.build_from_json import check_episode_assets, skeleton_compat


def _base_shot(**over):
    shot = {
        "shot_id": "S001",
        "camera": {"fov": 52.0, "loc": [0, 0, 0], "rot": [0, 0, 0]},
        "cut_start": 0,
        "cut_end": 90,
    }
    shot.update(over)
    return shot


def _base_episode(**over):
    ep = {
        "episode_id": "T001",
        "fps": 30,
        "resolution": [1280, 720],
        "shots": [_base_shot()],
    }
    ep.update(over)
    return ep


class ValidateEpisodeTest(unittest.TestCase):
    def test_minimal_valid(self):
        errors, warnings = validate_episode(_base_episode())
        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])

    def test_missing_required_key(self):
        ep = _base_episode()
        del ep["fps"]
        errors, _ = validate_episode(ep)
        self.assertTrue(any("fps" in e for e in errors))

    def test_duplicate_shot_id(self):
        ep = _base_episode(shots=[_base_shot(), _base_shot()])
        errors, _ = validate_episode(ep)
        self.assertTrue(any("重复" in e for e in errors))

    def test_bad_cut_range(self):
        errors, _ = validate_episode(_base_episode(shots=[_base_shot(cut_end=0)]))
        self.assertTrue(any("cut 区间非法" in e for e in errors))

    def test_interaction_frame_out_of_range(self):
        shot = _base_shot(interactions=[{"frame": 90, "type": "trigger_event",
                                         "target": "Door_01", "action": "Open"}])
        errors, _ = validate_episode(_base_episode(shots=[shot]))
        self.assertTrue(any("越界" in e for e in errors))

    def test_interaction_bad_type(self):
        shot = _base_shot(interactions=[{"frame": 10, "type": "teleport"}])
        errors, _ = validate_episode(_base_episode(shots=[shot]))
        self.assertTrue(any("type 非法" in e for e in errors))

    def test_interaction_missing_required_field(self):
        shot = _base_shot(interactions=[{"frame": 10, "type": "spawn_actor"}])
        errors, _ = validate_episode(_base_episode(shots=[shot]))
        self.assertTrue(any("asset" in e for e in errors))

    def test_transform_keys_out_of_order(self):
        shot = _base_shot(actor={
            "asset": "/Game/MV/Characters/SK_Shinbi",
            "transform_keys": [
                {"frame": 60, "loc": [0, 0, 0], "rot": [0, 0, 0]},
                {"frame": 30, "loc": [1, 0, 0], "rot": [0, 0, 0]},
            ]})
        errors, _ = validate_episode(_base_episode(shots=[shot]))
        self.assertTrue(any("升序" in e for e in errors))

    def test_transform_keys_frame_out_of_cut(self):
        shot = _base_shot(actor={
            "asset": "/Game/MV/Characters/SK_Shinbi",
            "transform_keys": [{"frame": 99, "loc": [0, 0, 0], "rot": [0, 0, 0]}]})
        errors, _ = validate_episode(_base_episode(shots=[shot]))
        self.assertTrue(any("越界" in e for e in errors))

    def test_root_motion_dual_write_warns(self):
        shot = _base_shot(actor={
            "asset": "/Game/MV/Characters/SK_Shinbi",
            "root_motion": True,
            "transform_keys": [{"frame": 0, "loc": [0, 0, 0], "rot": [0, 0, 0]}]})
        _, warnings = validate_episode(_base_episode(shots=[shot]))
        self.assertEqual(len(warnings), 1)
        self.assertIn("位移", warnings[0])


class AssetCheckTest(unittest.TestCase):
    MESH = "/Game/MV/Characters/SK_Shinbi"
    ANIM = "/Game/MV/Characters/Motions/Retargeted_GASP/Shinbi_idle_3s"
    FOREIGN_ANIM = "/Game/MV/Characters/Motions/Retargeted_GASP/Other_idle_3s"

    def test_missing_asset_fails(self):
        ep = _base_episode(shots=[_base_shot(actor={"asset": self.MESH, "anim": self.ANIM})])
        errors = check_episode_assets(ep, exists=lambda p: False)
        self.assertTrue(any("actor.asset" in e for e in errors))

    def test_skeleton_mismatch_fails(self):
        ep = _base_episode(shots=[_base_shot(actor={"asset": self.MESH, "anim": self.FOREIGN_ANIM})])
        errors = check_episode_assets(ep, exists=lambda p: True)
        self.assertTrue(any("骨架" in e for e in errors))

    def test_matching_skeleton_passes(self):
        ep = _base_episode(shots=[_base_shot(actor={"asset": self.MESH, "anim": self.ANIM})])
        errors = check_episode_assets(ep, exists=lambda p: True)
        self.assertEqual(errors, [])

    def test_spawn_actor_asset_missing_fails(self):
        shot = _base_shot(
            actor={"asset": self.MESH, "anim": self.ANIM},
            interactions=[{"frame": 45, "type": "spawn_actor", "asset": "/Game/MV/FX/BP_X"}])
        ep = _base_episode(shots=[shot])
        errors = check_episode_assets(ep, exists=lambda p: p != "/Game/MV/FX/BP_X")
        self.assertTrue(any("interactions[0].asset" in e for e in errors))


class SkeletonCompatTest(unittest.TestCase):
    def test_prefix_match(self):
        self.assertTrue(skeleton_compat("/Game/A/SK_Shinbi", "/Game/B/Shinbi_idle"))

    def test_prefix_mismatch(self):
        self.assertFalse(skeleton_compat("/Game/A/SK_Shinbi", "/Game/B/Manny_idle"))


class QaCliTest(unittest.TestCase):
    def test_qa_reports_fail_on_bad_contract(self):
        import json as _json
        import tempfile
        from workflow.s01_preprod import episode_contract
        bad = _base_episode(shots=[_base_shot(interactions=[
            {"frame": 90, "type": "trigger_event", "target": "Door", "action": "Open"}])])
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "bad.json")
            with open(p, "w", encoding="utf-8") as f:
                _json.dump(bad, f)
            verdict, errors, _, _ = episode_contract.check_episode(p)
        self.assertEqual(verdict, "FAIL")
        self.assertTrue(any("越界" in e for e in errors))

    def test_qa_missing_file_fails(self):
        from workflow.s01_preprod import episode_contract
        verdict, errors, _, _ = episode_contract.check_episode("<不存在>.json")
        self.assertEqual(verdict, "FAIL")
        self.assertTrue(any("不存在" in e for e in errors))


if __name__ == "__main__":
    unittest.main()

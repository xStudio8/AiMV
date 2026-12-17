# -*- coding: utf-8 -*-
"""017-B 资产目录四表与混合检索 mock 单测（不启动 UE）。"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MV = os.path.dirname(os.path.dirname(HERE))
if MV not in sys.path:
    sys.path.insert(0, MV)

from contract.asset_catalog import (
    add_asset, add_demand, demands_from_episode, empty_store, match_demands)


def _asset(aid="ENV_X", kind="scene", tags=None, **over):
    a = {"asset_id": aid, "path": "/Game/" + aid, "kind": kind,
         "license": "MIT", "commercial_ok": True, "tags": tags or ["elevator"]}
    a.update(over)
    return a


def _demand(did="D1", kind="scene", tags=None, **over):
    d = {"demand_id": did, "shot_id": "SH001", "kind": kind,
         "text": "电梯夜景", "tags": tags or ["elevator"]}
    d.update(over)
    return d


def _store():
    s = empty_store()
    add_asset(s, _asset("ENV_A", tags=["elevator", "night"]))
    return s


class CatalogTest(unittest.TestCase):
    def test_add_asset_requires_license(self):
        s = empty_store()
        with self.assertRaises(ValueError):
            add_asset(s, _asset("ENV_X", license=None))

    def test_add_asset_requires_commercial_ok(self):
        s = empty_store()
        with self.assertRaises(ValueError):
            add_asset(s, _asset("ENV_X", commercial_ok=False))

    def test_add_asset_records_tags_and_lineage(self):
        s = _store()
        self.assertIn("ENV_A", s["asset"])
        self.assertTrue(any(t["tag"] == "elevator" for t in s["tag"].values()))
        self.assertEqual(s["lineage"][-1]["op"], "ingest")


class MatchTest(unittest.TestCase):
    def test_tag_overlap_matches(self):
        plan, gap = match_demands(_store(), demands=[_demand()])
        self.assertEqual(plan[0]["status"], "matched")
        self.assertEqual(plan[0]["candidates"][0]["asset_id"], "ENV_A")
        self.assertEqual(gap, [])

    def test_unlicensed_asset_excluded(self):
        s = _store()
        # 无许可资产直接注入 store（绕过 add_asset 的入库拒绝），验证匹配侧排除
        s["asset"]["ENV_B"] = _asset("ENV_B", license=None, commercial_ok=False,
                                     tags=["elevator"])
        plan, gap = match_demands(s, demands=[_demand()])
        self.assertEqual(plan[0]["status"], "matched")
        self.assertTrue(all(c["asset_id"] != "ENV_B"
                            for c in plan[0]["candidates"]))

    def test_no_candidate_reports_generate(self):
        s = _store()
        plan, gap = match_demands(s, demands=[_demand("D2", tags=["飞船"])])
        self.assertEqual(plan[0]["status"], "generate")
        self.assertEqual(len(gap), 1)

    def test_blocked_status(self):
        s = _store()
        d = _demand("D2", tags=["elevator"], status="blocked")
        plan, gap = match_demands(s, demands=[d])
        self.assertEqual(plan[0]["status"], "blocked")
        self.assertEqual(len(gap), 1)


class DemandsFromEpisodeTest(unittest.TestCase):
    def test_scene_tags_passthrough(self):
        ep = {"shots": [{"shot_id": "SH001",
                         "label": "S01 INT. 电梯 - 夜"}]}
        script = {"scenes": [{"scene_id": "S01",
                              "tags": ["elevator", "night"]}]}
        demands = demands_from_episode(ep, script)
        self.assertEqual(demands[0]["kind"], "scene")
        self.assertIn("elevator", demands[0]["tags"])


if __name__ == "__main__":
    unittest.main()

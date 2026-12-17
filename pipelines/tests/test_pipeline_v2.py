# -*- coding: utf-8 -*-
"""V2 顺序管线契约测试：单一编号、状态诚实、真校验、失败即停。"""
import os
import sys
import unittest

_MV = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _MV not in sys.path:
    sys.path.insert(0, _MV)

from pipelines.orchestration import mv_pipeline_v2 as v2


class TestPipelineV2(unittest.TestCase):
    def test_single_stage_sequence(self):
        self.assertEqual(v2.STAGE_IDS[0], "s01_preprod")
        self.assertEqual(v2.STAGE_IDS[-1], "s12_post")
        self.assertEqual(len(v2.STAGE_IDS), 12)
        self.assertEqual(len(set(v2.STAGE_IDS)), 12)  # 唯一

    def test_plan_stop_and_skip(self):
        p = v2.plan("s04_anim", skip=("s03_rig",))
        ids = [x[0] for x in p]
        self.assertEqual(ids, ["s01_preprod", "s02_model", "s04_anim"])

    def test_planned_stages_are_skip(self):
        for sid in ("s06_pcg", "s07_fx", "s10_color", "s12_post"):
            verdict, detail = v2.run_stage("彩虹节拍", sid, "PLANNED")
            self.assertEqual(verdict, "SKIP", sid)
            self.assertIn("未实现", detail)

    def test_ue_step_without_real_is_skip(self):
        verdict, detail = v2.run_stage("彩虹节拍", "s03_rig", "UE_STEP")
        self.assertEqual(verdict, "SKIP")
        self.assertIn("--real", detail)

    def test_ready_stages_real_pass(self):
        for song in ("彩虹节拍", "钢铁心跳", "雪落长安", "晴空便利店"):
            for sid in ("s01_preprod", "s02_model", "s11_render"):
                verdict, detail = v2.run_stage(song, sid, "READY")
                self.assertEqual(verdict, "PASS", "%s/%s: %s" % (song, sid, detail))

    def test_ready_stage_unknown_song_fails(self):
        verdict, detail = v2.run_stage("不存在的歌", "s01_preprod", "READY")
        self.assertEqual(verdict, "FAIL")
        self.assertIn("缺失", detail)

    def test_main_fail_stops(self):
        # S1 缺失的歌：s01 通过，s02 FAIL，s03 不应执行
        rc = v2.main(["--song", "不存在的歌"])
        self.assertEqual(rc, 1)

    def test_dry_returns_zero(self):
        self.assertEqual(v2.main(["--song", "彩虹节拍", "--dry"]), 0)


if __name__ == "__main__":
    unittest.main()

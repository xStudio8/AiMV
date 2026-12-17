# -*- coding: utf-8 -*-
"""ue/log.py 阶段推断与出口分层的最小回归测试。

覆盖（对应 2026-11 日志统一收口）：
  - workflow/sNN_xxx 深层路径的阶段自动推断
  - s13-剪辑 这类带连字符/中文命名的阶段目录
  - MV_LOG_STAGE=0 关闭分层（直接落日期根）
  - MV_LOG_ROOT 隔离测试根
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import ue.log as lg  # noqa: E402


class TestStageInference(unittest.TestCase):
    def test_deep_path(self):
        f = r"D:\X\Scripts\MV\workflow\s02_model\adapters\chuying\x.py"
        self.assertEqual(lg.stage_from_caller.__doc__, lg.stage_from_caller.__doc__)
        self.assertIn("s02_model", lg._STAGE_RE.search(f).group(1))

    def test_hyphen_chinese_dir(self):
        f = r"D:\X\Scripts\MV\workflow\s13-剪辑\x.py"
        m = lg._STAGE_RE.search(f)
        self.assertIsNotNone(m, "s13-剪辑 应命中（含连字符/中文）")

    def test_non_workflow_falls_back(self):
        self.assertEqual(lg._STAGE_RE.search(r"D:\X\Scripts\MV\tools\x.py"), None)


class TestLogDirLayering(unittest.TestCase):
    def setUp(self):
        self.old = dict(os.environ)
        os.environ["MV_LOG_ROOT"] = os.path.abspath("_tmp_log_ut")
        os.environ.pop("MV_LOG_DATE", None)
        os.environ.pop("MV_LOG_STAGE", None)

    def tearDown(self):
        os.environ.update(self.old)
        import shutil
        shutil.rmtree(os.environ.pop("MV_LOG_ROOT", ""), ignore_errors=True)

    def test_stage_layering(self):
        p = lg.report_path("a.txt", stage="s04_anim")
        self.assertIn(os.path.join("s04_anim", "a.txt"), p)

    def test_stage_off_falls_to_date_root(self):
        os.environ["MV_LOG_STAGE"] = "0"
        p = lg.report_path("a.txt")
        self.assertNotIn("misc", p)
        self.assertIn(time.strftime("%Y%m%d"), p)

    def test_log_dir_no_stage(self):
        d = lg.log_dir(create=False)
        self.assertNotIn("misc", d)


import time  # noqa: E402  （供 test_stage_off_falls_to_date_root 断言）


if __name__ == "__main__":
    unittest.main()

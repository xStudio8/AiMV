# -*- coding: utf-8 -*-
"""drama SPEC 三方对账：drama/config/spec.py ↔ UE 侧单一事实源 ↔ 参考项目。

防止三处交付规格漂移（fps/res/unit/AgX 色彩口径）。参考项目路径来自用户
指定的开源短剧工程 D:/Assets/mv/workflow，缺失时跳过（允许无参考库环境）。
"""
import importlib.util
import os
import sys
import unittest

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))
_DRAMA = os.path.join(_ROOT, "MV", "workflow", "drama")
if _DRAMA not in sys.path:
    sys.path.insert(0, _DRAMA)

from config.spec import SPEC as DRAMA_SPEC  # noqa: E402

# UE 侧 spec 真源在 <ROOT>/MV/workflow（Assets/mv 已不存在）
_UE_WF = os.path.join(_ROOT, "MV", "workflow", "drama")
_REF_WF = "D:/Assets/mv/workflow"

# 与参考项目对账的核心键（帧范围为 drama/UE 各自装配期参数，不参与对账）
_SHARED_KEYS = ("fps", "res", "unit", "view_transform", "look",
                "display_device", "file_format", "color_mode")


def _load_spec_from(path):
    spec = importlib.util.spec_from_file_location("_ref_spec", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.SPEC


class TestSpecAlignment(unittest.TestCase):
    def test_drama_shared_keys(self):
        for key in _SHARED_KEYS:
            self.assertIn(key, DRAMA_SPEC, key)

    def test_align_ue_single_source(self):
        ue_spec = _load_spec_from(os.path.join(_UE_WF, "config", "spec.py"))
        for key in _SHARED_KEYS:
            self.assertEqual(DRAMA_SPEC[key], ue_spec[key],
                             "drama 与 UE 侧 %s 漂移" % key)

    def test_align_reference_project(self):
        if not os.path.isdir(_REF_WF):
            self.skipTest("参考项目不存在: %s" % _REF_WF)
        ref_spec = _load_spec_from(os.path.join(_REF_WF, "config", "spec.py"))
        for key in _SHARED_KEYS:
            self.assertEqual(DRAMA_SPEC[key], ref_spec[key],
                             "drama 与参考项目 %s 漂移" % key)


if __name__ == "__main__":
    unittest.main()

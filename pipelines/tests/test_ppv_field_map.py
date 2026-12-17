# -*- coding: utf-8 -*-
"""PPV 语义字段映射回归测试（纯 Python，不 import unreal）。

模块功能：验证 Content/Python/mv_pipeline 的 PPV 字段展开逻辑：
只映射已声明的 UE 属性，非 PPV 字段被跳过，不拿语义名硬写 UE。
"""
from __future__ import annotations

import importlib.util
import os
import sys
import unittest

_TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
_MV_ROOT = os.path.dirname(os.path.dirname(_TESTS_DIR))
_PROJECT = os.path.dirname(os.path.dirname(_MV_ROOT))
_PIPELINE = os.path.join(_PROJECT, "Content", "Python", "mv_pipeline", "mv_pipeline.py")


def _load_pipeline():
    name = "_mv_pipeline_ppv_test"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, _PIPELINE)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


class TestFlattenPPVFields(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mv = _load_pipeline()

    def test_color_fields_mapped(self):
        mapped, skipped = self.mv.flatten_ppv_fields({
            "white_balance": {"temp": -0.15, "tint": 0.05},
            "global": {"gain": [1.02, 0.99, 1.06]},
            "saturation": 1.12,
        })
        self.assertEqual(mapped, {
            "white_temp": -0.15, "white_tint": 0.05,
            "color_gain": [1.02, 0.99, 1.06], "color_saturation": 1.12,
        })
        self.assertEqual(skipped, [])

    def test_render_fields_mapped(self):
        mapped, skipped = self.mv.flatten_ppv_fields({
            "bloom": {"intensity": 0.85, "threshold": -0.2},
            "dof": {"fstop": 2.8},
            "motion_blur": {"amount": 0.4},
        })
        self.assertEqual(mapped, {
            "bloom_intensity": 0.85, "bloom_threshold": -0.2,
            "depth_of_field_fstop": 2.8, "motion_blur_amount": 0.4,
        })
        self.assertEqual(skipped, [])

    def test_non_ppv_fields_skipped(self):
        mapped, skipped = self.mv.flatten_ppv_fields({
            "directional_light": {"intensity": 0.6},
            "sky_light": {"intensity": 1.1},
            "fog": {"density": 0.035},
            "gi": "Lumen", "aa": "TSR",
            "mrq": {"preset": "/Game/x"},
            "mood_ref": "mv_001_neon",
        })
        # 已知非 PPV 字段静默跳过（不写、不报未知）
        self.assertEqual(mapped, {})
        self.assertEqual(skipped, [])

    def test_unknown_field_not_written(self):
        mapped, skipped = self.mv.flatten_ppv_fields({"mystery_key": 1})
        self.assertEqual(mapped, {})
        self.assertEqual(skipped, ["mystery_key"])

    def test_scalar_rule_with_dict_value_skipped(self):
        # saturation 期望标量；给 dict 时不应展开，避免写入无意义对象
        mapped, skipped = self.mv.flatten_ppv_fields({"saturation": {"x": 1}})
        self.assertEqual(mapped, {})
        self.assertEqual(skipped, ["saturation"])


if __name__ == "__main__":
    unittest.main()

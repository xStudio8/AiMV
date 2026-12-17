# -*- coding: utf-8 -*-
"""s06_pcg 配置校验、失败不落盘、预算一致性与文档回归（纯 Python）。

模块功能：锁定 proc_gen 的校验/写盘语义与 steps 四动作 verdict：
畸形输入不抛异常、非法配置不落盘、validate 与 correct/fix 同预算。
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import types
import unittest
from unittest import mock

_MV = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_S06 = os.path.join(_MV, "workflow", "s06_pcg")
_PROJECT = os.path.dirname(os.path.dirname(_MV))
if _MV not in sys.path:
    sys.path.insert(0, _MV)

from workflow.s06_pcg import proc_gen  # noqa: E402


def _scatter(**over):
    s = {"count": 10, "seed": 7, "bounds": [0, 100]}
    s.update(over)
    return s


def _fake_unreal():
    mod = types.ModuleType("unreal")
    setattr(mod, "log", lambda *args, **kwargs: None)
    return mod


def _load_steps():
    """steps.py 依赖 ue.stages.core 的 unreal 导入；用 fake 模块加载。"""
    with mock.patch.dict(sys.modules, {"unreal": _fake_unreal()}):
        import workflow.s06_pcg.steps as steps
        import workflow._runner.config_steps as config_steps
    return steps, config_steps


class TestValidateScatter(unittest.TestCase):
    def test_valid(self):
        ok, errs, total = proc_gen.validate_scatter([_scatter()])
        self.assertTrue(ok, errs)
        self.assertEqual(total, 10)
        self.assertEqual(errs, [])

    def test_numeric_string_count_kept(self):
        ok, errs, _ = proc_gen.validate_scatter([_scatter(count="10")])
        self.assertTrue(ok, errs)

    def test_non_list_and_empty(self):
        for bad in (None, {}, "x", 3, []):
            with self.subTest(bad=bad):
                ok, errs, total = proc_gen.validate_scatter(bad)
                self.assertFalse(ok)
                self.assertTrue(errs)
                self.assertEqual(total, 0)

    def test_non_dict_item(self):
        ok, errs, _ = proc_gen.validate_scatter(["x", None])
        self.assertFalse(ok)
        self.assertTrue(any("对象" in e for e in errs))

    def test_bad_count(self):
        for bad in ("abc", None, 0, -3, 2.5, True):
            with self.subTest(count=bad):
                ok, errs, _ = proc_gen.validate_scatter([_scatter(count=bad)])
                self.assertFalse(ok)
                self.assertTrue(any("count" in e for e in errs))

    def test_seed_required(self):
        s = _scatter()
        del s["seed"]
        ok, errs, _ = proc_gen.validate_scatter([s])
        self.assertFalse(ok)
        self.assertTrue(any("seed" in e for e in errs))
        ok, errs, _ = proc_gen.validate_scatter([_scatter(seed="fixed")])
        self.assertTrue(ok, errs)

    def test_bad_bounds(self):
        for bad in (None, [0], [0, 1, 2], "0,1", [False, 1], [0, True],
                    [float("nan"), 1], [1, 0], [5, 5]):
            with self.subTest(bounds=bad):
                ok, errs, _ = proc_gen.validate_scatter([_scatter(bounds=bad)])
                self.assertFalse(ok)
                self.assertTrue(any("bounds" in e for e in errs))

    def test_bad_budget(self):
        for bad in ("abc", 0, -1, True):
            with self.subTest(budget=bad):
                ok, errs, _ = proc_gen.validate_scatter([_scatter()], budget=bad)
                self.assertFalse(ok)
                self.assertTrue(any("budget" in e for e in errs))

    def test_over_budget(self):
        ok, errs, total = proc_gen.validate_scatter([_scatter(count=11)], budget=10)
        self.assertFalse(ok)
        self.assertTrue(any("预算" in e for e in errs))
        self.assertEqual(total, 11)


class TestWriteConfig(unittest.TestCase):
    def test_valid_write(self):
        with tempfile.TemporaryDirectory() as td:
            p, data = proc_gen.write_config("t", td, [_scatter()])
            assert p is not None
            self.assertTrue(os.path.isfile(p))
            self.assertTrue(data["valid"], data["errors"])
            self.assertEqual(data["schema"], "mv-pcg/v1")
            self.assertEqual(data["total_instances"], 10)
            self.assertEqual(data["budget"], proc_gen.DEFAULT_BUDGET)
            self.assertFalse(os.path.exists(p + ".tmp"))
            with open(p, encoding="utf-8") as f:
                self.assertEqual(json.load(f), data)

    def test_invalid_does_not_create(self):
        with tempfile.TemporaryDirectory() as td:
            out = os.path.join(td, "new_song")
            p, data = proc_gen.write_config("t", out, [_scatter(count=0)])
            self.assertIsNone(p)
            self.assertFalse(data["valid"])
            self.assertFalse(os.path.isdir(out))
            self.assertFalse(os.path.exists(os.path.join(out, "proc_config.json")))

    def test_invalid_does_not_overwrite(self):
        with tempfile.TemporaryDirectory() as td:
            p, _ = proc_gen.write_config("t", td, [_scatter()])
            assert p is not None
            with open(p, encoding="utf-8") as f:
                before = f.read()
            p2, data = proc_gen.write_config("t", td, [_scatter(count="abc")])
            self.assertIsNone(p2)
            self.assertFalse(data["valid"])
            with open(p, encoding="utf-8") as f:
                self.assertEqual(f.read(), before)

    def test_existing_budget_is_reused(self):
        with tempfile.TemporaryDirectory() as td:
            p, _ = proc_gen.write_config("t", td, [_scatter()], budget=100)
            assert p is not None
            with open(p, encoding="utf-8") as f:
                self.assertEqual(json.load(f)["budget"], 100)
            # 已有 budget=100 时，correct 不传预算也必须沿用 100
            p2, data = proc_gen.write_config("t", td, [_scatter(count=15)])
            self.assertEqual(p2, p)
            self.assertTrue(data["valid"], data["errors"])
            self.assertEqual(data["budget"], 100)

    def test_existing_low_budget_blocks_write(self):
        with tempfile.TemporaryDirectory() as td:
            proc_gen.write_config("t", td, [_scatter()], budget=10)
            p2, data = proc_gen.write_config("t", td, [_scatter(count=15)])
            self.assertIsNone(p2)
            self.assertFalse(data["valid"])
            self.assertEqual(data["budget"], 10)

    def test_missing_budget_defaults(self):
        with tempfile.TemporaryDirectory() as td:
            with open(os.path.join(td, "proc_config.json"), "w", encoding="utf-8") as f:
                json.dump({"schema": "mv-pcg/v1", "scatters": []}, f)
            _, data = proc_gen.write_config("t", td, [_scatter()])
            self.assertTrue(data["valid"], data["errors"])
            self.assertEqual(data["budget"], proc_gen.DEFAULT_BUDGET)


class TestStepsActions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.steps, cls.config_steps = _load_steps()

    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.addCleanup(self._td.cleanup)
        self.root = self._td.name
        self.patch = mock.patch.object(self.config_steps, "_CONFIG_ROOT", self.root)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.song = "s06_test"
        self.cfg_dir = os.path.join(self.root, self.song)
        self.cfg = os.path.join(self.cfg_dir, "proc_config.json")

    def _actions(self):
        return self.steps.s6_pcg({"args": {"song": self.song}})

    def _write_cfg(self, data):
        os.makedirs(self.cfg_dir, exist_ok=True)
        with open(self.cfg, "w", encoding="utf-8") as f:
            json.dump(data, f)

    def test_validate_missing_config(self):
        verdict, payload = self._actions()["validate"]({})
        self.assertEqual(verdict, "FAIL")
        self.assertIn("缺 proc_config.json", payload["error"])

    def test_validate_non_dict_config(self):
        self._write_cfg([1, 2, 3])
        verdict, payload = self._actions()["validate"]({})
        self.assertEqual(verdict, "FAIL")
        self.assertIn("对象", payload["error"])

    def test_validate_missing_scatters(self):
        self._write_cfg({"schema": "mv-pcg/v1", "budget": 10})
        verdict, payload = self._actions()["validate"]({})
        self.assertEqual(verdict, "FAIL")
        self.assertIn("scatters", payload["error"])

    def test_validate_budget_null_uses_default(self):
        self._write_cfg({"schema": "mv-pcg/v1", "budget": None,
                         "scatters": [_scatter()]})
        verdict, _ = self._actions()["validate"]({})
        self.assertEqual(verdict, "PASS")

    def test_validate_low_budget_fails(self):
        self._write_cfg({"schema": "mv-pcg/v1", "budget": 10,
                         "scatters": [_scatter(count=15)]})
        verdict, payload = self._actions()["validate"]({})
        self.assertEqual(verdict, "FAIL")
        self.assertIn("预算", payload["error"])

    def test_correct_requires_scatters(self):
        verdict, _ = self._actions()["correct"]({})
        self.assertEqual(verdict, "FAIL")
        self.assertFalse(os.path.exists(self.cfg))

    def test_correct_invalid_does_not_write(self):
        ctx = {"args": {"song": self.song,
                        "scatters": [_scatter(count="abc")]}}
        verdict, payload = self.steps.s6_pcg(ctx)["correct"](ctx)
        self.assertEqual(verdict, "FAIL")
        self.assertIsNone(payload["out"])
        self.assertFalse(os.path.exists(self.cfg))

    def test_correct_valid_writes(self):
        ctx = {"args": {"song": self.song, "scatters": [_scatter()]}}
        verdict, payload = self.steps.s6_pcg(ctx)["correct"](ctx)
        self.assertEqual(verdict, "PASS")
        self.assertTrue(os.path.isfile(self.cfg))
        self.assertTrue(payload["data"]["valid"])

    def test_fix_low_budget_keeps_existing(self):
        self._write_cfg({"schema": "mv-pcg/v1", "budget": 10,
                         "total_instances": 10, "scatters": [_scatter()],
                         "valid": True, "errors": []})
        with open(self.cfg, encoding="utf-8") as f:
            before = f.read()
        ctx = {"args": {"song": self.song, "scatters": [_scatter(count=15)]}}
        verdict, payload = self.steps.s6_pcg(ctx)["fix"](ctx)
        self.assertEqual(verdict, "FAIL")
        self.assertIsNone(payload["out"])
        with open(self.cfg, encoding="utf-8") as f:
            self.assertEqual(f.read(), before)


class TestDocsAndContract(unittest.TestCase):
    def _read(self, name):
        with open(os.path.join(_S06, name), encoding="utf-8") as f:
            return f.read()

    def test_readme_matches_modules(self):
        text = self._read("README.md")
        self.assertNotIn("planned", text)
        self.assertNotIn("无 `steps.py`", text)
        for token in ("steps.py", "proc_gen.py", "proc_config.json", "thin"):
            self.assertIn(token, text)

    def test_agents_matches_modules(self):
        text = self._read("AGENTS.md")
        self.assertNotIn("s06_procedural —", text)
        for token in ("steps.py", "proc_gen.py", "proc_config.json"):
            self.assertIn(token, text)

    def test_registry_status_thin(self):
        from ue.stages.registry import STAGES
        entry = next(s for s in STAGES if s["id"] == "s06_pcg")
        self.assertEqual(entry["status"], "thin")

    def test_config_location_unchanged(self):
        _, config_steps = _load_steps()
        self.assertEqual(os.path.basename(config_steps._CONFIG_ROOT), "config")
        self.assertEqual(os.path.basename(os.path.dirname(
            config_steps._CONFIG_ROOT)), "MV")
        self.assertIn("proc_config.json", self._read("steps.py"))


if __name__ == "__main__":
    unittest.main()

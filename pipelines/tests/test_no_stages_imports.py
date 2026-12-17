# -*- coding: utf-8 -*-
"""目录分层门禁：ue/ 不碰 DCC，全仓不再 import 旧的 stages 包。"""
import os
import re
import sys
import unittest

_MV = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _MV not in sys.path:
    sys.path.insert(0, _MV)

STAGES_IMPORT = re.compile(r"^\s*(from|import)\s+stages(\.|\s|$)", re.M)
# 只拦真实 import bpy 或执行 blender.exe（subprocess/Popen/runpy 调用），
# 不误报 contract/paths.py 里 BLENDER_CMD 的字符串常量声明。
BLENDER_TOUCH = re.compile(
    r"^\s*(?:import\s+bpy\b|from\s+bpy\b)|"
    r"^\s*.*(?:subprocess|Popen|os\.system|runpy).*blender\.exe", re.M)


def _py_files(*roots):
    for root in roots:
        base = os.path.join(_MV, root)
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = [d for d in dirnames if d != "__pycache__"]
            for name in filenames:
                if name.endswith(".py"):
                    yield os.path.join(dirpath, name)


def _read(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


class TestLayering(unittest.TestCase):
    def test_no_module_imports_the_old_stages_package(self):
        offenders = [p for p in _py_files("ue", "dcc_blender", "contract",
                                         "pipelines", "workflow", "qa")
                     if STAGES_IMPORT.search(_read(p))]
        self.assertEqual(offenders, [])

    def test_ue_and_contract_never_touch_blender(self):
        # ue/XCC_Standard 是历史遗留的 Blender↔UE 混合集成包，
        # 其 xcc_step2_blender / xcc_real_standardize 明确用 Blender Python 跑，
        # 不参与 UE 侧 import，按目录边界排除（该包自有 xcc_paths 做路径解析）。
        def _in_xcc(path):
            return os.path.join("ue", "XCC_Standard") in path.replace("/", os.sep)

        offenders = [p for p in _py_files("ue", "contract")
                     if not _in_xcc(p) and BLENDER_TOUCH.search(_read(p))]
        self.assertEqual(offenders, [])

    def test_registry_resolves_the_real_mv_root(self):
        from ue.stages import registry
        self.assertEqual(registry._mv_root(None), _MV)

    def test_registry_has_no_broken_contract_rows(self):
        from ue.stages import registry
        bad = [(lv, lb, dt) for lv, lb, dt in registry.check(_MV)
               if lv == "FAIL"]
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()

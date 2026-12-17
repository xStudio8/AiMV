# -*- coding: utf-8 -*-
"""根目录只留内核/入口/已知工具；legacy 是冻结区，不得被 import。"""
import os
import sys
import unittest

_MV = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _MV not in sys.path:
    sys.path.insert(0, _MV)

from ue.stages import registry

ALLOWED_EXTRA = set()

FROZEN_BLENDER = {
    "make_mv.py", "make_mv_blend.py", "render_chuying_mv.py", "build_mv.py",
    "build_all_shots.py", "build_shot_anim.py", "arp_motion_pipeline.py",
    "assemble_master_vse.py", "make_mv_full.ps1", "render_chuying_mv.ps1",
    "scheduler.ps1",
}


class TestRootLayout(unittest.TestCase):
    def test_root_py_is_kernel_entry_or_known_tool(self):
        allowed = set(registry.KERNEL_MODULES) | set(registry.PUBLIC_ENTRIES) | ALLOWED_EXTRA
        found = {n for n in os.listdir(_MV)
                 if n.endswith(".py") and os.path.isfile(os.path.join(_MV, n))}
        self.assertEqual(sorted(found - allowed), [])

    def test_doctor_guard_is_removed(self):
        self.assertFalse(os.path.exists(os.path.join(_MV, "mv_doctor_guard.py")))
        self.assertFalse(os.path.exists(os.path.join(_MV, "legacy", "mv_doctor_guard.py")))

    # 002-T002（宪章"不删除，只归档"；001-T038 建 legacy/ue_pre_separation/ 归档区）：
    # 冻结归档区已随目录收编迁至 Saved/MV/_Bak（原 MV/legacy/ 并入），存在合法、禁止被 import。
    ARCHIVE_ZONE = os.path.join(os.path.dirname(os.path.dirname(_MV)), "Saved", "MV", "_Bak")

    def test_legacy_is_frozen_archive_zone(self):
        legacy = self.ARCHIVE_ZONE
        self.assertTrue(os.path.isdir(legacy), "归档区 Saved/MV/_Bak/ 必须存在")
        self.assertGreater(len(os.listdir(legacy)), 0, "归档区不应为空")
        for name in FROZEN_BLENDER:
            self.assertFalse(os.path.exists(os.path.join(_MV, "pipelines", name)), name)

    def test_legacy_is_not_imported(self):
        bad = []
        for root, dirs, files in os.walk(_MV):
            dirs[:] = [d for d in dirs if d not in ("legacy", "__pycache__")]
            for name in files:
                if not name.endswith(".py"):
                    continue
                path = os.path.join(root, name)
                with open(path, encoding="utf-8", errors="replace") as f:
                    for i, line in enumerate(f, 1):
                        s = line.strip()
                        if s.startswith(("import ", "from ")) and "mv_doctor_guard" in s:
                            bad.append("%s:%d" % (os.path.relpath(path, _MV), i))
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()

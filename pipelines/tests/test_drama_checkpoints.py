# -*- coding: utf-8 -*-
"""registry↔磁盘一致性守卫：每个检查点槽位必须有 <name>_check.py 落盘。

fix 脚本可选（缺省时 runner -Mode fix 报"缺脚本" FAIL，允许渐进补齐）。
"""
import os
import sys
import unittest

_DRAMA = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                      "workflow", "drama")
if _DRAMA not in sys.path:
    sys.path.insert(0, _DRAMA)

from registry import CHECKPOINT_STEPS, CHECKPOINT_STAGE_DIRS  # noqa: E402


class TestCheckpointScriptsOnDisk(unittest.TestCase):
    def test_all_check_scripts_exist(self):
        missing = []
        for num, name, stage_dir, _label in CHECKPOINT_STEPS:
            path = os.path.join(_DRAMA, stage_dir, "%s_check.py" % name)
            if not os.path.isfile(path):
                missing.append(path)
        self.assertEqual(missing, [], "缺 check 脚本: %r" % missing)

    def test_check_scripts_define_main(self):
        for num, name, stage_dir, _label in CHECKPOINT_STEPS:
            path = os.path.join(_DRAMA, stage_dir, "%s_check.py" % name)
            with open(path, "r", encoding="utf-8") as fh:
                src = fh.read()
            self.assertIn("def main(", src,
                          "%s 缺 main() 入口" % os.path.basename(path))
            self.assertIn("common.finish(", src,
                          "%s 未走统一报告出口" % os.path.basename(path))

    def test_stage_dirs_exist(self):
        for num, _name, stage_dir, _label in CHECKPOINT_STEPS:
            self.assertTrue(os.path.isdir(os.path.join(_DRAMA, stage_dir)),
                            "缺阶段目录: %s" % stage_dir)


if __name__ == "__main__":
    unittest.main()

# -*- coding: utf-8 -*-
"""render_layout 输出布局单测：路径约定 + 标记门控清理，全部用临时目录。"""
import json
import os
import sys
import tempfile
import unittest

_MV = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _MV not in sys.path:
    sys.path.insert(0, _MV)

from pipelines.render import render_layout


class TestRenderLayout(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = self._tmp.name
        self.job = "songA"

    def tearDown(self):
        self._tmp.cleanup()

    def _frames(self):
        return render_layout.frames_dir(self.job, root=self.root)

    def _touch_frames(self):
        frames = self._frames()
        os.makedirs(frames, exist_ok=True)
        with open(os.path.join(frames, "frame.0001.png"), "w", encoding="utf-8") as f:
            f.write("png")
        return frames

    def test_paths(self):
        self.assertEqual(self._frames(), os.path.join(self.root, self.job))
        self.assertEqual(
            render_layout.mp4_path(self.job, root=self.root),
            os.path.join(self.root, self.job + ".mp4"))
        self.assertEqual(
            render_layout.marker_path(self.job, root=self.root),
            os.path.join(self.root, self.job, ".mv_render_job.json"))

    def test_marker_gated_cleanup(self):
        frames = self._touch_frames()
        self.assertFalse(render_layout.cleanup_frames(self.job, root=self.root))
        self.assertTrue(os.path.isdir(frames))

        with open(render_layout.mp4_path(self.job, root=self.root), "wb") as f:
            f.write(b"mp4")
        render_layout.write_marker(self.job, {"ok": True}, root=self.root)
        self.assertTrue(render_layout.cleanup_frames(self.job, root=self.root))
        self.assertFalse(os.path.exists(frames))

    def test_mismatched_marker_no_cleanup(self):
        frames = self._touch_frames()
        with open(render_layout.mp4_path(self.job, root=self.root), "wb") as f:
            f.write(b"mp4")
        with open(render_layout.marker_path(self.job, root=self.root), "w", encoding="utf-8") as f:
            json.dump({"job": "otherJob", "name": "otherJob"}, f)
        self.assertFalse(render_layout.cleanup_frames(self.job, root=self.root))
        self.assertTrue(os.path.isdir(frames))

    def test_missing_mp4_no_cleanup(self):
        frames = self._touch_frames()
        render_layout.write_marker(self.job, {"ok": True}, root=self.root)
        self.assertFalse(render_layout.cleanup_frames(self.job, root=self.root))
        self.assertTrue(os.path.isdir(frames))


if __name__ == "__main__":
    unittest.main()

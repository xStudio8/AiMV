# -*- coding: utf-8 -*-
"""短预览像素验收：首/中/末帧可见角色与帧间运动（无 GPU、无外部图像库）。"""
import ast
import os
import struct
import sys
import tempfile
import unittest
import zlib

_MV = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
if _MV not in sys.path:
    sys.path.insert(0, _MV)

from workflow.s11_render.verify_render_frames import verify_frames  # noqa: E402


def _chunk(tag, data):
    return (struct.pack(">I", len(data)) + tag + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff))


def _write_png(path, width, height, pixel_fn):
    rows = []
    for y in range(height):
        row = bytearray(b"\x00")
        for x in range(width):
            row.extend(pixel_fn(x, y))
        rows.append(bytes(row))
    png = (b"\x89PNG\r\n\x1a\n"
           + _chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
           + _chunk(b"IDAT", zlib.compress(b"".join(rows)))
           + _chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    return path


def _motion_frames(folder):
    paths = []
    for i, shift in enumerate((0, 1, 2)):
        def pixel(x, y, shift=shift):
            if 1 <= y <= 2 and shift <= x <= shift + 1:
                return (230, 40, 40)
            return (15, 15, 20)
        paths.append(_write_png(os.path.join(folder, "frame_%02d.png" % i),
                                4, 4, pixel))
    return paths


class TestRenderQa(unittest.TestCase):
    def test_preview_with_visible_motion_passes(self):
        with tempfile.TemporaryDirectory() as td:
            result = verify_frames(_motion_frames(td))
            self.assertEqual(result["verdict"], "PASS", result["problems"])
            self.assertEqual(len(result["frames"]), 3)
            self.assertTrue(all(r["visible_ratio"] > 0 for r in result["frames"]))
            self.assertGreater(result["motion_ratio"], 0)

    def test_empty_stage_fails(self):
        with tempfile.TemporaryDirectory() as td:
            paths = [_write_png(os.path.join(td, "frame_%02d.png" % i),
                                4, 4, lambda x, y: (10, 10, 12))
                     for i in range(3)]
            result = verify_frames(paths)
            self.assertEqual(result["verdict"], "FAIL")
            self.assertTrue(any("空舞台" in p or "可见像素" in p
                                for p in result["problems"]))

    def test_renderer_has_preview_and_60_frame_batches(self):
        with open(os.path.join(_MV, "ue", "render_mv.py"), encoding="utf-8") as f:
            source = f.read()
        tree = ast.parse(source, filename="ue/render_mv.py")
        names = {n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
        self.assertTrue({"run_preview", "run_full", "build_batches"} <= names)
        self.assertIn("DEFAULT_BATCH_SIZE = 60", source)
        self.assertIn("verify_render_frames", source)

    def test_outer_shim_has_retry_and_low_memory_guard(self):
        with open(os.path.join(_MV, "render_mv.py"), encoding="utf-8") as f:
            source = f.read()
        tree = ast.parse(source, filename="render_mv.py")
        names = {n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
        self.assertTrue({"run_with_retry", "launch_guard"} <= names)
        self.assertIn("launch_editor.bat", source)
        self.assertIn("Saved", source)


if __name__ == "__main__":
    unittest.main()

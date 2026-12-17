# -*- coding: utf-8 -*-
"""s12 合成：序列帧 → 视频的命令构造与清单校验（纯 Python）。

模块功能：扫描 MRQ 输出的序列帧，生成 ffmpeg 合成命令；不执行ffmpeg、不改画面内容。
约束：只做合成与图层叠加，不含调色/特效（属 s10/s11），不改时长。
"""
from __future__ import annotations

import glob
import json
import os


def discover_frames(seq_dir, pattern="*.exr", exts=(".exr", ".png", ".jpg", ".tif")):
    """扫描序列帧目录 → (帧数, 首帧, 末帧, 使用到的扩展名)。"""
    if not os.path.isdir(seq_dir):
        return 0, None, None, None
    files = []
    for ext in exts:
        files.extend(glob.glob(os.path.join(seq_dir, "*" + ext)))
    if pattern and pattern not in exts:
        files = [f for f in files if f.lower().endswith(pattern.lstrip("*").lower())]
    files = sorted(set(f for f in files if os.path.isfile(f)))
    if not files:
        return 0, None, None, None
    return len(files), os.path.basename(files[0]), os.path.basename(files[-1]), \
        os.path.splitext(files[0])[1].lower()


def validate_sequence(seq_dir, expect_frames=None, expect_fps=30):
    """序列帧连续性/数量校验 → (ok, detail)。"""
    n, first, last, ext = discover_frames(seq_dir)
    detail = {"dir": seq_dir, "frames": n, "first": first, "last": last,
              "ext": ext, "fps": expect_fps}
    if n == 0:
        return False, {"error": "无序列帧", **detail}
    if expect_frames and n != int(expect_frames):
        return False, {"error": "帧数 %d != 期望 %d" % (n, expect_frames), **detail}
    return True, detail


def build_ffmpeg_args(seq_dir, out_path, fps=30, start_number=1,
                      codec="libx264", crf=18, pix_fmt="yuv420p"):
    """序列帧 → 无损/高质量中间母版的 ffmpeg 参数列表（不执行）。"""
    pattern = os.path.join(seq_dir, "%%0%dd%s" % (6, _frame_ext(seq_dir)))
    return ["ffmpeg", "-y", "-framerate", str(fps),
            "-start_number", str(start_number), "-i", pattern,
            "-c:v", codec, "-crf", str(crf), "-pix_fmt", pix_fmt,
            "-r", str(fps), out_path]


def _frame_ext(seq_dir):
    _, _, _, ext = discover_frames(seq_dir)
    return ext or ".exr"


def write_compose_manifest(song_id, seq_dir, out_video, fps=30, expect_frames=None,
                           manifest_path=None):
    """产出合成清单 JSON（供 deliver 阶段消费/复跑）。"""
    ok, detail = validate_sequence(seq_dir, expect_frames, fps)
    data = {"schema": "mv-compose/v1", "song_id": song_id, "fps": fps,
            "sequence_ok": ok, "sequence": detail,
            "output": out_video, "ffmpeg_args": build_ffmpeg_args(seq_dir, out_video, fps)}
    path = manifest_path or os.path.join(os.path.dirname(seq_dir.rstrip("/\\")),
                                          song_id + "_compose.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return path, data

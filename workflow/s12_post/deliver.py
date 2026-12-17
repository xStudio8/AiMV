# -*- coding: utf-8 -*-
"""s12 交付：视频母版转码/封装命令生成（纯 Python，不执行 ffmpeg）。

模块功能：按发布要求生成 ffmpeg 转码命令与交付清单；不改时长、不调色、不加特效。
母版 ProRes 422 HQ / 分发版 H.264（依据 Assets/mv/AGENTS.md 10_Grading 约定）。
"""
from __future__ import annotations

import json
import os


PROFILES = {
    "master": {"ext": ".mov", "args": ["-c:v", "prores_ks", "-profile:v", "2",
                                       "-pix_fmt", "yuv422p10le"]},
    "h264":   {"ext": ".mp4", "args": ["-c:v", "libx264", "-crf", "18",
                                       "-pix_fmt", "yuv420p", "-movflags", "+faststart"]},
    "vertical": {"ext": ".mp4", "args": ["-vf", "scale=1080:1920",
                                         "-c:v", "libx264", "-crf", "20",
                                         "-pix_fmt", "yuv420p", "-movflags", "+faststart"]},
}


def build_transcode_args(src, out_path, profile="h264", audio=None):
    """源视频 → 发布版本的 ffmpeg 参数列表（不执行）。"""
    if profile not in PROFILES:
        raise KeyError("未知交付档 %r，可用: %s" % (profile, sorted(PROFILES)))
    args = ["ffmpeg", "-y", "-i", src] + PROFILES[profile]["args"]
    if audio:
        args += ["-i", audio, "-c:a", "aac", "-b:a", "192k", "-shortest"]
    args.append(out_path)
    return args


def write_delivery_manifest(song_id, src, out_dir, profiles=("master", "h264"),
                            audio=None, manifest_path=None):
    """生成交付清单：每个 profile 的命令 + 目标路径。"""
    os.makedirs(out_dir, exist_ok=True)
    jobs = []
    for p in profiles:
        out = os.path.join(out_dir, song_id + "_" + p + PROFILES[p]["ext"])
        jobs.append({"profile": p, "output": out,
                     "ffmpeg_args": build_transcode_args(src, out, p, audio)})
    data = {"schema": "mv-delivery/v1", "song_id": song_id, "source": src,
            "audio": audio, "jobs": jobs}
    path = manifest_path or os.path.join(out_dir, song_id + "_delivery.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return path, data

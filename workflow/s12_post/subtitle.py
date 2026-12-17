# -*- coding: utf-8 -*-
"""s12 字幕：歌词时间戳 → SRT 字幕文件（纯 Python，不改画面/时长）。

模块功能：把 suno_style.json 的 lyrics[{t,line}] 转成标准 SRT，供合成阶段烧录。
不调 ffmpeg/外部工具，只产出字幕文本与命令片段。
"""
from __future__ import annotations

import json
import os


def _srt_time(seconds):
    """秒 → SRT 时间戳 HH:MM:SS,mmm。"""
    s = max(0.0, float(seconds))
    h = int(s // 3600)
    m = int((s % 3600) // 60)
    sec = int(s % 60)
    ms = int(round((s - int(s)) * 1000))
    if ms == 1000:
        sec += 1
        ms = 0
    return "%02d:%02d:%02d,%03d" % (h, m, sec, ms)


def build_srt(lyrics, duration_s=None, tail=4.0):
    """歌词 → SRT 文本。每句显示到下一句开始；末句用 duration 或 tail 秒。"""
    if not lyrics:
        return ""
    rows = []
    for i, item in enumerate(lyrics):
        start = float(item.get("t", 0))
        end = (float(lyrics[i + 1]["t"]) if i + 1 < len(lyrics)
               else (float(duration_s) if duration_s else start + tail))
        if end <= start:
            end = start + 1.0
        rows.append("%d\n%s --> %s\n%s\n" % (
            i + 1, _srt_time(start), _srt_time(end), str(item.get("line", ""))))
    return "\n".join(rows)


def write_srt(song_id, out_path=None, config_root=None):
    """从 Scripts/MV/config/<song_id>/suno_style.json 生成 SRT，返回路径。"""
    if config_root is None:
        config_root = os.path.abspath(os.path.join(
            os.path.dirname(__file__), "..", "..", "config"))
    src = os.path.join(config_root, song_id, "suno_style.json")
    with open(src, encoding="utf-8") as f:
        style = json.load(f)
    out = out_path or os.path.join(config_root, song_id, "subtitle.srt")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8-sig") as f:
        f.write(build_srt(style.get("lyrics") or [], style.get("duration_sec")))
    return out


def ffmpeg_subtitle_args(srt_path, style="FontName=Microsoft YaHei,FontSize=36,PrimaryColour=&H00FFFFFF"):
    """返回 libass 烧录参数列表（大小/位置由合成阶段决定）。"""
    p = str(srt_path).replace("\\", "/").replace(":", "\\:")
    return ["-vf", "subtitles=%s:force_style='%s'" % (p, style)]

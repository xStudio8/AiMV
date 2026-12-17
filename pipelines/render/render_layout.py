# -*- coding: utf-8 -*-
"""渲染产物布局：统一 PNG 帧目录、MP4 成片与作业标记的落盘位置。

模块功能：为 MV 渲染管线提供 Saved/MV/Render 下的帧目录、成片路径与标记读写，
用标记文件门禁帧目录清理，避免误删未成片或不属于本作业的产物。
"""
import json
import os
import shutil

_HERE = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(_HERE))))
RENDER_ROOT = os.path.join(_PROJECT_ROOT, "Saved", "MV", "Render")


def frames_dir(job, root=None):
    return os.path.join(root or RENDER_ROOT, job)


def mp4_path(job, root=None):
    return os.path.join(root or RENDER_ROOT, job + ".mp4")


def marker_path(job, root=None):
    return os.path.join(frames_dir(job, root), ".mv_render_job.json")


def write_marker(job, meta, root=None):
    path = marker_path(job, root)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    data = dict(meta)
    data["name"] = job
    data["job"] = job
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return path


def should_cleanup(job, root=None):
    marker = marker_path(job, root)
    if not os.path.isfile(marker):
        return False
    try:
        with open(marker, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (ValueError, OSError):
        return False
    if data.get("job") != job or data.get("name") != job:
        return False
    return os.path.isfile(mp4_path(job, root))


def cleanup_frames(job, root=None):
    if not should_cleanup(job, root):
        return False
    shutil.rmtree(frames_dir(job, root))
    return True

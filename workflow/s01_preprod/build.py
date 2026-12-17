# -*- coding: utf-8 -*-
"""s01 前期: 目录 / 段落表 / 时间线 helper (owner: setup_mv_project.py)。"""
import os
import sys

_SETUP = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _SETUP not in sys.path:
    sys.path.insert(0, _SETUP)

import unreal  # noqa: E402

from workflow._runner.ue_helpers import log  # noqa: E402


FOLDERS = [
    "/Game/MV",
    "/Game/MV/Blueprints",
    "/Game/MV/Characters",
    "/Game/MV/Characters/LanYing/Textures",
    "/Game/MV/Motions",
    "/Game/MV/Music",
    "/Game/MV/Sequences",
    "/Game/MV/RenderPresets",
    "/Game/MV/Maps",
]

MUSIC_ASSET = "/Game/MV/Music/彩虹节拍音频"


def _find_sections_json():
    """在 Assets/MV/<song>/sections.json 找段落表; 找不到返回 None。
    song 由 MUSIC_ASSET 基名去 '音频' 后缀得到 (如 彩虹节拍音频 → 彩虹节拍)。"""
    try:
        song = (MUSIC_ASSET or "").rsplit("/", 1)[-1].replace("音频", "") or "彩虹节拍"
        cand = os.path.join(unreal.Paths.project_dir(), "Assets", "MV", song, "sections.json")
        if os.path.isfile(cand):
            return cand
    except Exception:
        pass
    return None


def _load_section_cuts():
    """读取段落边界: 返回 (total_len, [(start,end),...]) 或 (None,None)。
    复用 mv_sections 数据层; 任何失败都退回 None(调用方按 4 等分处理)。"""
    p = _find_sections_json()
    if not p:
        return None, None
    try:
        here = os.path.dirname(os.path.abspath(__file__))
        if here not in sys.path:
            sys.path.insert(0, here)
        from mv_sections import load, validate, to_frames
        d = load(p)
        errs = validate(d)
        if errs:
            log("sections.json 校验失败, 退回等分: %s" % errs[0])
            return None, None
        cuts = [(s, e) for (_, s, e) in to_frames(d)]
        total = cuts[-1][1] if cuts else None
        log("已从 sections.json 载入 %d 段分镜" % len(cuts))
        return total, cuts
    except Exception as e:
        log("sections.json 读取失败, 退回等分: %s" % e)
        return None, None


def make_folders():
    for f in FOLDERS:
        if not unreal.EditorAssetLibrary.does_directory_exist(f):
            unreal.EditorAssetLibrary.make_directory(f)
            log("created folder: %s" % f)
    return True

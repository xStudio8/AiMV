# -*- coding: utf-8 -*-
"""contract/episode_render_inputs.py — episode 渲染参数提取与校验（纯数据层）。

模块功能：从 episode 契约提取 MRQ 渲染参数并校验一致性，唯一实现。
消费方：Content/Python/episode_render_executor.py（UE 内）与
tests/mock 单测共用本函数；不 import unreal、不启动进程。
"""
import re

EPISODE_ID_PATTERN = re.compile(r"^[A-Za-z0-9_\-]+$")


def episode_seq_path(episode_id):
    """episode_id → 已装配主序列的 /Game 路径（015 build_from_json 同款命名）。"""
    return "/Game/MV/Sequences/%s/EP_%s" % (episode_id, episode_id)


def extract_render_params(ep, seq_display_rate=None):
    """从契约提取渲染参数；返回 (params, errors)。

    params: {episode_id, fps, resolution, map, seq_path,
             frame_start, frame_end, out_dir_name}
    seq_display_rate: 已装配主序列的 display_rate（UE 内读回传入）；
    提供时校验与契约 fps 一致（不一致即 FAIL，防变速）。
    本函数只做纯校验，任何 IO 由调用方负责。
    """
    errors = []
    if not isinstance(ep, dict):
        return None, ["契约根必须是 JSON 对象"]

    episode_id = ep.get("episode_id")
    if not episode_id or not EPISODE_ID_PATTERN.match(str(episode_id)):
        errors.append("episode_id 非法（须 [A-Za-z0-9_-]+）: %r" % (episode_id,))

    fps = ep.get("fps")
    if not isinstance(fps, int) or fps < 1:
        errors.append("fps 须为正整数: %r" % (fps,))
    elif seq_display_rate is not None and int(seq_display_rate) != fps:
        errors.append("契约 fps=%s 与序列 display_rate=%s 不一致（防变速）"
                      % (fps, seq_display_rate))

    res = ep.get("resolution")
    if (not isinstance(res, list) or len(res) != 2
            or not all(isinstance(v, int) and v > 0 for v in res)):
        errors.append("resolution 须为 [宽, 高] 两个正整数: %r" % (res,))

    map_path = ep.get("map")
    if not map_path or not str(map_path).startswith("/Game/"):
        errors.append("map 须为 /Game 关卡路径: %r" % (map_path,))

    shots = ep.get("shots") or []
    cut_ends = [s.get("cut_end") for s in shots
                if isinstance(s.get("cut_end"), int)]
    if not cut_ends:
        errors.append("shots 为空或无合法 cut_end，无法确定渲染帧段")
    frame_end = max(cut_ends) if cut_ends else 0

    params = {
        "episode_id": episode_id,
        "fps": fps,
        "resolution": res,
        "map": map_path,
        "seq_path": episode_seq_path(episode_id) if episode_id else None,
        "frame_start": 0,
        "frame_end": frame_end,
        "out_dir_name": episode_id,
    }
    return params, errors


def count_expected_frames(params):
    """按契约帧段计算预期 PNG 帧数（start 含、end 排他）。"""
    return max(0, params["frame_end"] - params["frame_start"])

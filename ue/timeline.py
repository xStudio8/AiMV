# -*- coding: utf-8 -*-
"""MV 编排层 (UE 侧): 按 sections.json 把段落排进主序列。

模块功能：按 sections.json 幂等创建 Master 与 SEC_* 子序列并接上 SubSequence 轨与音频对齐。
只依赖 mv_common; 不持有任何镜头/动画业务知识 (业务内容由 mv_pipeline_* 在 S3 填充)。
设计依据: Docs/MV音乐短片管线架构设计.md 第 4 节。

已验证范式: MovieSceneSubTrack + sub_sequence 接子序列 (见 mv_pipeline_mmd.wire_camera)。
已知坑: MovieSceneMarker 全仓 0 命中, write_markers 内 try/except 降级, 绝不崩溃。
"""
import unreal

from ue.common import (SEQX, TRKX, ensure_master, set_range, log)
from contract.sections import (validate, to_frames, section_seq_path, master_seq_path,
                         section_length_frames, SectionsError)


def ensure_level_sequence(path, fps, length_frames=None):
    """幂等创建/加载 LevelSequence, 设置帧率与播放范围。

    新建 LevelSequence 默认 playback=0..150; 子序列不显式设置就会一直停在
    这个范围, 段内 section 若用绝对帧会全部落在时间轴之外 -> 打开是空白。
    """
    if unreal.EditorAssetLibrary.does_asset_exist(path):
        seq = unreal.EditorAssetLibrary.load_asset(path)
    else:
        d = path.rsplit("/", 1)[0]
        name = path.rsplit("/", 1)[-1]
        unreal.EditorAssetLibrary.make_directory(d)
        seq = unreal.AssetToolsHelpers.get_asset_tools().create_asset(
            name, d, unreal.LevelSequence, unreal.LevelSequenceFactoryNew())
    if seq is None:
        raise SectionsError("cannot create level sequence: %s" % path)
    SEQX.set_display_rate(seq, unreal.FrameRate(int(fps), 1))
    if length_frames is not None:
        SEQX.set_playback_start(seq, 0)
        SEQX.set_playback_end(seq, int(length_frames))
    return seq


def build_master(cfg, audio_len_frames=None):
    """建/载导演层主序列 (放 <MV名>/Sections/ 下, 不覆盖现有 MV_Master_<模型>)。"""
    cfg["MASTER_SEQ"] = master_seq_path(cfg["MV_NAME"], cfg["CHAR_MESH"])
    seq = ensure_master(cfg)
    if audio_len_frames is not None:
        SEQX.set_playback_start(seq, 0)
        SEQX.set_playback_end(seq, audio_len_frames)
    log("master -> %s" % cfg["MASTER_SEQ"])
    return seq


def ensure_section_sequence(cfg, sec, length_frames=None):
    """幂等创建段落子序列 SEC_<id>, 长度与 master 上该段一致。"""
    path = section_seq_path(cfg["MV_NAME"], sec["id"])
    seq = ensure_level_sequence(path, cfg["FPS"], length_frames)
    log("section seq -> %s (0..%s)" % (path, length_frames))
    return seq


def wire_sections(cfg, master, d):
    """在主序列上加一条 SubSequence Track, 每段一个 section, 段间交叠 transition_frames。

    重叠逻辑: section i 范围 = [max(0, start_i - transition), end_i],
    与 section i+1 的 [start_{i+1} - transition, end_{i+1}] 在边界处重叠 transition 帧。
    """
    fps = int(d["fps"])
    transition = int(d.get("transition_frames", 0) or 0)
    frames = to_frames(d)

    # 取(或建) 唯一 SubSequence Track, 并清空旧 section 以幂等重建
    tracks = SEQX.find_tracks_by_type(master, unreal.MovieSceneSubTrack)
    sub_track = tracks[0] if tracks else SEQX.add_track(master, unreal.MovieSceneSubTrack)
    for t in tracks:
        for s in list(TRKX.get_sections(t)):
            try:
                TRKX.remove_section(t, s)
            except Exception:
                pass

    created = 0
    for (sid, st, en) in frames:
        length = section_length_frames(d, st, en)
        sec_seq = ensure_section_sequence(cfg, {"id": sid}, length)
        sec = None
        for attempt in (lambda: TRKX.add_section(sub_track), lambda: sub_track.add_section()):
            try:
                sec = attempt()
                break
            except Exception:
                sec = None
        if not sec:
            raise SectionsError("cannot add subsequence section for %s" % sid)
        s0 = max(0, st - transition)
        set_range(sec, s0, en)
        linked = False
        for prop in ("sub_sequence", "SubSequence"):
            try:
                sec.set_editor_property(prop, sec_seq)
                linked = True
                break
            except Exception:
                continue
        if not linked:
            # 不计 created, 抛错让调用方 (mv_pipeline_sections._wire 的 @step) 记步骤失败,
            # 避免「写入失败但 verdict OK」
            raise SectionsError(
                "段 %s 子序列属性写入失败, 需手动把 SEC_%s 拖入 SubTrack" % (sid, sid))
        created += 1
    log("wired %d subsection sections on master (transition=%d)" % (created, transition))
    return created


def write_markers(cfg, master, d):
    """在段落 start 处尝试写 marker。MovieSceneMarker 的 UE5.8 Python API 未经验证,
    任何失败都降级为返回 0, 不抛异常、不崩溃 (段边界见 frame_table 报告)。
    幂等: 写入前先清掉已存在 marker, 避免重跑累积。"""
    try:
        fps = int(d["fps"])
        # 幂等: 移除旧 marker (get/remove API 同样未经验证, 失败降级)
        try:
            n_old = SEQX.get_marked_frame_count(master)
            for idx in range(n_old - 1, -1, -1):
                SEQX.remove_marked_frame(master, idx)
            if n_old:
                log("markers cleared: %d (幂等重建)" % n_old)
        except Exception:
            pass  # 清理 API 不可用时保守放行, 宁可累积不阻断主流程
        added = 0
        for s in d["sections"]:
            f = int(round(float(s["start"]) * fps))
            try:
                ok = SEQX.add_marked_frame(master, f)
                if ok:
                    added += 1
            except Exception:
                log("WARN: MovieSceneMarker API 不可用, 降级跳过 marker (段边界见帧表)")
                return 0
        log("markers added: %d" % added)
        return added
    except Exception as e:
        log("WARN: write_markers degraded (%s)" % e)
        return 0


def align_master(cfg, master, audio_len_frames, d):
    """主序列长度对齐音频; 取 max(音频长度, 段落末帧) 保证不溢出, 并允许 1~2 帧圆整误差。"""
    last_end = max((en for (_, _, en) in to_frames(d)), default=0)
    total = max(audio_len_frames, last_end)
    SEQX.set_playback_start(master, 0)
    SEQX.set_playback_end(master, total)
    TOL = 2
    for (sid, st, en) in to_frames(d):
        if en > total + TOL:
            raise SectionsError("section %s end %d exceeds master length %d" % (sid, en, total))
    log("master length aligned to %d frames (audio=%d, sections=%d)" % (total, audio_len_frames, last_end))
    return True

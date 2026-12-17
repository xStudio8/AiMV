# -*- coding: utf-8 -*-
"""管线层: 主序列装配 / 动画编排 (owner: setup_mv_project.py + mv_pipeline_ue.py)。"""
import os
import sys

_SETUP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SETUP not in sys.path:
    sys.path.insert(0, _SETUP)

import traceback  # noqa: E402

import unreal  # noqa: E402

from mv_common import add_music_track, step  # noqa: E402
from workflow._runner.ue_helpers import log  # noqa: E402
from workflow.s01_preprod.build import MUSIC_ASSET, _load_section_cuts  # noqa: E402


MASTER_SEQ_PATH = "/Game/MV/Sequences/MV_Master"

MASTER_FPS = 30

DEFAULT_LENGTH = 2700  # 无音乐时的默认长度 90s


def build_master_sequence():
    SEQX = unreal.MovieSceneSequenceExtensions
    TRKX = unreal.MovieSceneTrackExtensions
    SECX = unreal.MovieSceneSectionExtensions
    at = unreal.AssetToolsHelpers.get_asset_tools()
    if unreal.EditorAssetLibrary.does_asset_exist(MASTER_SEQ_PATH):
        seq = unreal.EditorAssetLibrary.load_asset(MASTER_SEQ_PATH)
    else:
        seq = at.create_asset("MV_Master", "/Game/MV/Sequences",
                              unreal.LevelSequence, unreal.LevelSequenceFactoryNew())
    if not seq:
        raise RuntimeError("cannot create MV_Master")
    log("master sequence ready: %s" % MASTER_SEQ_PATH)

    # ---------- 音乐 ----------
    wave = None
    dur = 0.0
    if unreal.EditorAssetLibrary.does_asset_exist(MUSIC_ASSET):
        wave = unreal.EditorAssetLibrary.load_asset(MUSIC_ASSET)
        try:
            dur = float(wave.get_editor_property("duration"))
        except Exception:
            dur = 0.0
        log("music loaded: %s  duration=%.1fs" % (MUSIC_ASSET, dur))
    else:
        log("WARN: music asset not found at %s (可手动拖到 Music 轨)" % MUSIC_ASSET)

    # 段落优先: 若 Assets/MV/<song>/sections.json 存在, 主序列长度取末段 end
    sec_total, sec_cuts = _load_section_cuts()
    total_len = sec_total if sec_total else DEFAULT_LENGTH
    if total_len == DEFAULT_LENGTH and wave and dur > 0:
        total_len = max(1, int(round(dur * MASTER_FPS)) + 1)
    if sec_total:
        log("master length driven by sections.json: %d frames" % total_len)
    try:
        SEQX.set_display_rate(seq, unreal.FrameRate(MASTER_FPS, 1))
        SEQX.set_playback_start(seq, 0)
        SEQX.set_playback_end(seq, total_len)
        log("sequence: %sfps, %d frames (%.1fs)" % (MASTER_FPS, total_len, total_len / MASTER_FPS))
    except Exception:
        log("warn: set display rate failed")
        traceback.print_exc()

    # ---------- 轨道 ----------
    cuts = SEQX.find_tracks_by_type(seq, unreal.MovieSceneCameraCutTrack)
    cut_track = cuts[0] if cuts else SEQX.add_track(seq, unreal.MovieSceneCameraCutTrack)
    auds = SEQX.find_tracks_by_type(seq, unreal.MovieSceneAudioTrack)
    audio_track = auds[0] if auds else SEQX.add_track(seq, unreal.MovieSceneAudioTrack)
    log("tracks ready: CameraCut + Audio")

    # ---------- 相机绑定 ----------
    actor_sub = None
    try:
        actor_sub = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    except Exception:
        pass
    actors = actor_sub.get_all_level_actors() if actor_sub else \
        unreal.EditorLevelLibrary.get_all_level_actors()
    cams = [a for a in actors
            if isinstance(a, unreal.CineCameraActor)
            and a.get_actor_label().startswith("MV_Cam_")]
    cams.sort(key=lambda a: a.get_actor_label())

    existing_bindings = {}
    try:
        for b in SEQX.get_bindings(seq):
            existing_bindings[b.get_name()] = b
    except Exception:
        pass

    binding_ids = []
    for cam in cams:
        label = cam.get_actor_label()
        b = existing_bindings.get(label)
        if b is None:
            b = SEQX.add_possessable(seq, cam)
        try:
            b.set_name(label)
        except Exception:
            pass
        if b is None:
            log("warn: binding failed for %s" % label)
            continue
        if label not in existing_bindings:
            log("binding added: %s" % label)
        bid = None
        try:
            bid = SEQX.get_binding_id(seq, b)
        except Exception:
            try:
                bid = b.get_editor_property("binding_id")
            except Exception:
                pass
        if bid is not None:
            binding_ids.append((label, bid))

    # ---------- 相机分镜 ----------
    n = len(binding_ids)
    if n > 0:
        existing = []
        try:
            existing = TRKX.get_sections(cut_track)
        except Exception:
            existing = []
        if len(existing) > 0:
            log("camera cut sections already exist (%d), skip" % len(existing))
        else:
            # 段落优先: sections.json 给出真实分镜边界; 否则 4 等分
            if sec_cuts:
                cut_pairs = [(s, e) for (s, e) in sec_cuts if e > s]
                log("camera cuts driven by sections.json: %d shots" % len(cut_pairs))
            else:
                shot = total_len // n
                cut_pairs = [(i * shot, (i + 1) * shot if i < n - 1 else total_len)
                             for i in range(n)]
            for i, (start, end) in enumerate(cut_pairs):
                if end <= start:
                    continue
                label, bid = binding_ids[i % n]
                sec = None
                for attempt in (lambda: TRKX.add_section(cut_track),
                                lambda: cut_track.add_section()):
                    try:
                        sec = attempt()
                        break
                    except Exception:
                        sec = None
                if not sec:
                    log("WARN: cannot create camera cut section via script "
                        "(到 Sequencer 里拖相机到 Camera Cuts 轨即可)")
                    break
                _set_section_range(sec, start, end)
                ok3 = False
                try:
                    sec.set_editor_property("camera_binding_id", bid)
                    ok3 = True
                except Exception:
                    pass
                log("shot %d: %s  frames %d-%d (bind=%s)" % (i + 1, label, start, end, ok3))

    # ---------- 音乐段 ----------
    if wave:
        try:
            cur_secs = []
            try:
                cur_secs = TRKX.get_sections(audio_track)
            except Exception:
                pass
            if len(cur_secs) == 0 and total_len > 1:
                sec = None
                for attempt in (lambda: TRKX.add_section(audio_track),
                                lambda: audio_track.add_section()):
                    try:
                        sec = attempt()
                        break
                    except Exception:
                        sec = None
                if sec:
                    _set_section_range(sec, 0, total_len)
                    ok = False
                    try:
                        sec.set_editor_property("sound", wave)
                        ok = True
                    except Exception:
                        try:
                            sec.set_editor_property("Sound", wave)
                            ok = True
                        except Exception:
                            log("audio section props: %s" %
                                [p for p in dir(sec) if "sound" in p.lower()])
                    log("audio section created (sound attached=%s)" % ok)
            else:
                log("audio sections exist (%d), skip" % len(cur_secs))
        except Exception:
            log("warn: audio section issue")
            traceback.print_exc()

    return seq


def _set_section_range(sec, start, end):
    """设置 section 帧范围 (UE5.8 正确方式: set_range 两个 int)"""
    try:
        unreal.MovieSceneSectionExtensions.set_range(sec, start, end)
        return True
    except Exception:
        return False


@step("add music track")
def _music_step(cfg, seq):
    # add_music_track 返回 False = 音频绑定失败; step 装饰器只认异常, 须抛错记失败
    if not add_music_track(cfg, seq):
        raise RuntimeError("add_music_track 绑定音频失败 (成片将无声)")
    return True

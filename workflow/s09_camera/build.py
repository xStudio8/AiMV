# -*- coding: utf-8 -*-
"""s09 相机: 镜头切分 / 相机机位轨 (owner: mv_pipeline_sections_fill.py + mv_pipeline_ue.py)。

镜头规划唯一实现已收敛到 contract/shot_plan.py；本模块只 re-export 旧名字，
并保留 UE 侧建轨/相机运动代码。
"""
import os
import sys

_SETUP = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _SETUP not in sys.path:
    sys.path.insert(0, _SETUP)

import unreal  # noqa: E402

from mv_common import SEQX, TRKX, get_world, log, step  # noqa: E402
from contract.shot_plan import (  # noqa: E402
    CAMERA_ACTORS, ENERGY_SHOT_BEATS, ROLE_CAM_POOL, SHOT_PLAN,
    beats_for_energy as _beats_for_energy,
    plan_section_shots,
    role as _role,
)



def _camera_cut_track(seq):
    """取 (必要时建) CameraCutTrack, 清空旧段 —— 多子段只需清这一次。"""
    tracks = SEQX.find_tracks_by_type(seq, unreal.MovieSceneCameraCutTrack)
    track = tracks[0] if tracks else SEQX.add_track(seq, unreal.MovieSceneCameraCutTrack)
    for s in list(TRKX.get_sections(track)):
        try:
            TRKX.remove_section(track, s)
        except Exception:
            pass
    return track


def _add_cut(track, seq, cam_binding, f0, f1):
    """加一个 CameraCut 子段并绑相机 binding id (不清轨; 清轨由 _camera_cut_track 做)。"""
    sec = None
    for attempt in (lambda: TRKX.add_section(track), lambda: track.add_section()):
        try:
            sec = attempt()
            break
        except Exception:
            sec = None
    unreal.MovieSceneSectionExtensions.set_range(sec, int(f0), int(f1))
    bid = None
    try:
        bid = SEQX.get_binding_id(seq, cam_binding)
    except Exception:
        pass
    if bid is None:
        raise RuntimeError("cannot get binding id for %s" % cam_binding.get_name())
    try:
        sec.set_editor_property("camera_binding_id", bid)
    except Exception as e:
        raise RuntimeError("camera cut bind failed: %s" % e)


def _key_transform_shot(binding, base_loc, move, start_f, end_f):
    from mv_common import set_range
    track = None
    for t in binding.get_tracks():
        if isinstance(t, unreal.MovieScene3DTransformTrack):
            track = t
            break
    if track is None:
        track = binding.add_track(unreal.MovieScene3DTransformTrack)
    sec = track.add_section()
    set_range(sec, start_f, end_f)
    chans = sec.get_channels_by_type(unreal.MovieSceneScriptingDoubleChannel)
    if len(chans) < 3:
        raise RuntimeError("transform section channels < 3")
    for axis in range(3):
        base = [base_loc.x, base_loc.y, base_loc.z][axis]
        mv = [move[0], move[1], move[2]][axis]
        chans[axis].add_key(unreal.FrameNumber(int(start_f)), base)
        chans[axis].add_key(unreal.FrameNumber(int(end_f)), base + mv)


@step("setup multi-camera cuts")
def setup_cameras(cfg, seq, total):
    world = get_world()
    cam_actors = []
    for i, c in enumerate(cfg.get("CAMERAS") or []):
        label = "MV_Cam%d" % (i + 1)
        actor = None
        for a in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.CineCameraActor):
            if a.get_actor_label() == label:
                actor = a
                break
        if not actor:
            actor = unreal.EditorLevelLibrary.spawn_actor_from_class(
                unreal.CineCameraActor,
                unreal.Vector(c["loc"][0], c["loc"][1], c["loc"][2]),
                unreal.Rotator(roll=0.0, pitch=0.0, yaw=float(c["yaw"])))
            actor.set_actor_label(label)
        actor.set_actor_location(unreal.Vector(*c["loc"]), False, False)
        actor.set_actor_rotation(unreal.Rotator(roll=0.0, pitch=0.0, yaw=float(c["yaw"])), False)
        comp = actor.get_editor_property("camera_component")
        try:
            comp.set_editor_property("focal_length", float(c["focal"]))
        except Exception:
            pass
        cam_actors.append(actor)
    if not cam_actors:
        log("no cameras configured, keep existing camera cuts")
        return True
    log("%d cameras ready" % len(cam_actors))

    bindings = []
    for actor in cam_actors:
        label = actor.get_actor_label()
        b = None
        for bb in SEQX.get_bindings(seq):
            if bb.get_name() == label:
                b = bb
                break
        if b is None:
            b = SEQX.add_possessable(seq, actor)
            try:
                b.set_name(label)
            except Exception:
                pass
        for t in list(b.get_tracks()):
            if isinstance(t, unreal.MovieScene3DTransformTrack):
                b.remove_track(t)
        bindings.append(b)

    cuts = SEQX.find_tracks_by_type(seq, unreal.MovieSceneCameraCutTrack)
    cut_track = cuts[0] if cuts else SEQX.add_track(seq, unreal.MovieSceneCameraCutTrack)
    for s in list(TRKX.get_sections(cut_track)):
        TRKX.remove_section(cut_track, s)

    beat = int(cfg.get("BEAT_CUT_FRAMES") or 0)
    if beat <= 0:
        # 未显式指定时, 按 BPM 对齐到拍点 (默认 120BPM)
        bpm = float(cfg.get("BPM", 120) or 120)
        beat = max(1, int(round(60.0 / bpm * cfg["FPS"])))
        log("BEAT_CUT 未指定, 按 BPM=%.0f 推算每拍 %d 帧" % (bpm, beat))
    max_f = int(cfg.get("MAX_SHOT_FRAMES", 240))
    pts = {0, total}
    f = beat
    while beat > 0 and f < total:
        pts.add(f)
        f += beat
    # 超长段递归对半切, 直到每段都 <= max_f (原实现只切一层)
    def split_long(points):
        pts_sorted = sorted(points)
        extra = set()
        prev = pts_sorted[0]
        for e in pts_sorted[1:]:
            if e - prev > max_f:
                mid = prev + (e - prev) // 2
                extra.add(mid)
            prev = e
        return extra

    while True:
        extra = split_long(pts)
        if not extra:
            break
        pts |= extra
    pts = sorted(pts)

    # CROSSFADE: 与相邻镜头交叠 xf 帧 (真溶解由 S3 后处理遮罩实现, 此处先铺好交叠区)
    xf = max(0, int(cfg.get("CROSSFADE_FRAMES", 0) or 0))
    pts_sorted = pts
    shot_no = 0
    for pos, (s, e) in enumerate(zip(pts_sorted[:-1], pts_sorted[1:])):
        if e - s <= 0:
            continue
        ss = s - xf if (xf and pos > 0) else s   # 非首段起点前移, 与上一段交叠
        ee = e
        idx = shot_no % len(cam_actors)
        sec = cut_track.add_section()
        from mv_common import set_range
        set_range(sec, ss, ee)
        oid = unreal.MovieSceneObjectBindingID()
        oid.set_editor_property("guid", bindings[idx].get_editor_property("binding_id"))
        for fn in (lambda: sec.set_camera_binding_id(oid),
                   lambda: sec.set_editor_property("camera_binding_id", oid)):
            try:
                fn()
                break
            except Exception:
                continue
        move = cfg["CAMERAS"][idx].get("move") or (0.0, 0.0, 0.0)
        try:
            _key_transform_shot(bindings[idx], cam_actors[idx].get_actor_location(), move, s, e)
            mv = "move" if any(move) else "static"
        except Exception as ex:
            log("WARN: 相机运动关键帧失败(%s), 该镜头静止" % ex)
            mv = "static(fallback)"
        log("  shot%02d cam%d frames %d-%d (%s)" % (shot_no + 1, idx + 1, s, e, mv))
        shot_no += 1
    log("camera cuts composed: %d shots" % shot_no)
    return True

# -*- coding: utf-8 -*-
"""P1 相机优化 · 编辑器会话内执行: 节拍对齐镜头切分 + 逐镜头推近运镜。

用法 (GUI 编辑器控制台, 当前关卡 MV_Stage):
    import sys; sys.path.append(r"<工程根>\Scripts\MV")
    import _debug._camera_shots_editor as cs; cs.run()

设计 (依据《商业级MV优化路线图.md》P1-1/P1-3 与分镜对齐规范):
  - 卡点: 优先读 sections.json "beats" 拍点网格 (P1-2 节拍级卡点),
    缺失时回退 bpm=120 → 1 拍 = 15 帧 (30fps) 均匀网格; 镜头长度对齐节拍倍数
  - warm(副歌): 4 拍/镜头 (2s) 快切, 机位轮转 Wide→Close→Side→High
  - neutral(主歌): 8 拍/镜头 (4s) 双镜头
  - cold(intro/outro): 整段单镜头, 慢推
  - 运镜: 每镜头 Transform 轨首尾关键帧, 相机向舞台中心推进 ~10% (dolly-in)
绑定在编辑器会话内创建 (possessable 无头不解析, 见教训记录), 幂等可重跑。
"""
import os
import sys
import json

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import unreal
import mv_paths as P
from mv_sections import split_shots  # 正式实现 (P1-2), 本文件不再重复定义

SEQX = unreal.MovieSceneSequenceExtensions
TRKX = unreal.MovieSceneTrackExtensions

CAMERA_ORDER = ["MV_Cam_Wide", "MV_Cam_Close", "MV_Cam_Side", "MV_Cam_High"]
# light 属性 → (镜头节拍数, 机位轮转)
SHOT_PLAN = {
    "warm":    (4,  True),   # 副歌快切
    "neutral": (8,  True),   # 主歌中速
    "cold":    (0,  False),  # 整段单镜头
}
DOLLY_FRAC = 0.10  # 每镜头向中心推进比例


def find_label(world, label):
    for a in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.Actor):
        if a.get_actor_label() == label:
            return a
    return None


def possess(seq, actor, name):
    for b in SEQX.get_bindings(seq):
        if b.get_name() == name:
            return b
    b = SEQX.add_possessable(seq, actor)
    try:
        b.set_name(name)
    except Exception:
        pass
    return b


def dolly_track(seq, binding, cam, center, f0, f1):
    """Transform 轨: f0 原位 → f1 向中心推进 DOLLY_FRAC。幂等: 复用已有轨清段落。"""
    tracks = [t for t in binding.get_tracks()
              if t.get_class().get_name() == "MovieScene3DTransformTrack"]
    track = tracks[0] if tracks else binding.add_track(unreal.MovieScene3DTransformTrack)
    for s in list(TRKX.get_sections(track)):
        try:
            TRKX.remove_section(track, s)
        except Exception:
            pass
    s = TRKX.add_section(track)
    unreal.MovieSceneSectionExtensions.set_range(s, f0, f1)
    loc = cam.get_actor_location()
    to_c = center - loc
    end_loc = loc + to_c * DOLLY_FRAC
    try:
        chs = unreal.MovieSceneSectionExtensions.get_channels_by_type(
            s, unreal.MovieSceneScriptingDoubleChannel)
    except Exception:
        chs = s.get_channels()
    # 通道顺序: LocationX,Y,Z / RotationX,Y,Z / ScaleX,Y,Z
    if len(chs) >= 9:
        for i, v in ((0, end_loc.x), (1, end_loc.y), (2, end_loc.z)):
            try:
                chs[i].add_key(unreal.FrameNumber(int(f1)), float(v))
            except Exception as e:
                unreal.log_warning("[CAMSHOT] %s loc key err: %s" % (binding.get_name(), e))
    else:
        unreal.log_warning("[CAMSHOT] %s transform channels=%d, 跳过推近"
                           % (binding.get_name(), len(chs)))


def run(report_path=None):
    world = unreal.EditorLevelLibrary.get_editor_world()
    unreal.log("[CAMSHOT] world=%s" % world.get_name())
    if "MV_Stage" not in world.get_path_name():
        unreal.log_error("[CAMSHOT] 请先加载 /Game/MV/Maps/MV_Stage")
        return False

    cams = {n: find_label(world, n) for n in CAMERA_ORDER}
    missing = [n for n, a in cams.items() if a is None]
    if missing:
        unreal.log_error("[CAMSHOT] 缺相机: %s" % missing)
        return False
    center = unreal.Vector(0.0, 0.0, 0.0)

    with open(P.SECTIONS_JSON, "r", encoding="utf-8") as f:
        d = json.load(f)
    fps = int(d["fps"])
    bpm = float(d.get("bpm", 120.0))
    beat = fps * 60.0 / bpm  # 每拍帧数
    beats_info = d.get("beats") or {}
    beats = beats_info.get("beats") if isinstance(beats_info, dict) else None
    L = ["world=%s bpm=%s beat=%0.1f beats_src=%s" % (
        world.get_path_name(), bpm, beat, "sections.json" if beats else "uniform-grid")]

    for sec in d["sections"]:
        seq_path = P.section_seq_game(sec["id"])
        seq = unreal.EditorAssetLibrary.load_asset(seq_path)
        if seq is None:
            L.append("MISSING SEC_%s" % sec["id"])
            continue
        length = SEQX.get_playback_end(seq) - SEQX.get_playback_start(seq)
        beats_per_shot, rotate = SHOT_PLAN.get(sec.get("light"), SHOT_PLAN["neutral"])
        sec_start = int(round(float(sec["start"]) * fps))
        shots = split_shots(length, beats_per_shot, beat, beats=beats, sec_start=sec_start)
        n_shots = len(shots)

        # 清旧 CameraCut 重建
        cuts = SEQX.find_tracks_by_type(seq, unreal.MovieSceneCameraCutTrack)
        track = cuts[0] if cuts else SEQX.add_track(seq, unreal.MovieSceneCameraCutTrack)
        for s in list(TRKX.get_sections(track)):
            try:
                TRKX.remove_section(track, s)
            except Exception:
                pass

        n_cams = len(CAMERA_ORDER)
        shot_desc = []
        for i, (f0, f1) in enumerate(shots):
            if rotate:
                cam_name = CAMERA_ORDER[i % n_cams]
            else:
                cam_name = sec.get("cam") or CAMERA_ORDER[0]
            cam = cams[cam_name]
            cam_b = possess(seq, cam, cam_name)
            cut = TRKX.add_section(track)
            unreal.MovieSceneSectionExtensions.set_range(cut, f0, f1)
            bid = SEQX.get_binding_id(seq, cam_b)
            cut.set_editor_property("camera_binding_id", bid)
            dolly_track(seq, cam_b, cam, center, f0, f1)
            shot_desc.append("%s %d-%d" % (cam_name, f0, f1))
        unreal.EditorAssetLibrary.save_asset(seq_path, only_if_is_dirty=False)
        L.append("SEC_%s(%s): %d shots [%s]" % (sec["id"], sec.get("light"),
                                                n_shots, " | ".join(shot_desc)))
        unreal.log("[CAMSHOT] SEC_%s done: %d shots" % (sec["id"], n_shots))

    if report_path:
        with open(report_path, "w", encoding="utf-8") as f:
            f.write("\n".join(L))
    unreal.log("[CAMSHOT] 完成, 请 Ctrl+S 保存关卡; 副歌应为 2s 快切+轮转机位")
    return True

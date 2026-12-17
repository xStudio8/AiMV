# -*- coding: utf-8 -*-
"""编辑器内修复全部 SEC_* 绑定 (复刻 SEC_Intro 手工修复模式: 绑定当前关卡里的演员与相机)。

用法: 在 GUI 编辑器 Python 控制台执行 (必须先加载 /Game/MV/Maps/MV_Stage):
    import sys; sys.path.append(r"<工程根>\Scripts\MV")
    import _debug._fix_sections_in_editor as fix; fix.run()

前提: 舞台上有 LanRuo (SkeletalMeshActor) 与 MV_Cam_Wide/Close/Side/High。
脚本幂等: 清旧绑定重建; 结束后手动 Ctrl+S 保存关卡 (或在弹窗确认)。
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import mv_paths as P
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import unreal

SEQX = unreal.MovieSceneSequenceExtensions
TRKX = unreal.MovieSceneTrackExtensions

CAMERA_ORDER = ["MV_Cam_Wide", "MV_Cam_Side", "MV_Cam_Close", "MV_Cam_High"]

try:
    from contract import light_presets as _lp
    _d = _lp.load()

    def _preset(light):
        p = _lp.resolve(_d, tone=light)
        if not p:
            return None
        key = p["lights"]["key"]
        return (float(key["temperature"]), float(key["intensity"]) / 8.0)
except Exception:
    _d = None

    def _preset(light):
        # 加载失败回退内置最小表 (与 s08_light/build.py fallback 一致)
        return {"cold": (8500.0, 1.2), "neutral": (6500.0, 1.0), "warm": (3800.0, 1.3)}.get(light)


def find_label(label):
    for a in unreal.GameplayStatics.get_all_actors_of_class(
            unreal.EditorLevelLibrary.get_editor_world(), unreal.Actor):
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


def load_sections_json():
    import json
    with open(P.SECTIONS_JSON, "r", encoding="utf-8") as f:
        return json.load(f)


def drive_light(seq, keylight, f0, temp, intensity):
    """MV_KeyLight 序列驱动: Temperature/Intensity 关键帧 (段落灯光随时间变化)。"""
    klb = possess(seq, keylight, "MV_KeyLight")
    for prop, path, value in (("Temperature", "LightComponent.Temperature", temp),
                              ("Intensity", "LightComponent.Intensity", intensity)):
        tracks = [t for t in klb.get_tracks()
                  if t.get_class().get_name() == "MovieSceneFloatTrack"]
        track = tracks[0] if tracks else klb.add_track(unreal.MovieSceneFloatTrack)
        secs = [s for s in TRKX.get_sections(track)]
        s = secs[0] if secs else TRKX.add_section(track)
        try:
            s.set_property_name_and_path(prop, path)
        except Exception as e:
            unreal.log_warning("[FIXSEC] %s property bind err: %s" % (prop, e))
            continue
        try:
            ch = s.get_channels()[0]
            ch.add_key(unreal.FrameNumber(f0), float(value))
        except Exception as e:
            unreal.log_warning("[FIXSEC] %s key err: %s" % (prop, e))


def run():
    world = unreal.EditorLevelLibrary.get_editor_world()
    unreal.log("[FIXSEC] world=%s" % world.get_name())

    lanruo = find_label("LanRuo")
    cams = {n: find_label(n) for n in CAMERA_ORDER}
    if lanruo is None:
        unreal.log_error("[FIXSEC] 场景里找不到 LanRuo, 请先确认已加载 MV_Stage")
        return
    missing = [n for n, a in cams.items() if a is None]
    if missing:
        unreal.log_error("[FIXSEC] 场景里找不到相机: %s" % missing)
        return
    unreal.log("[FIXSEC] LanRuo + 4 相机全部就位")
    keylight = find_label("MV_KeyLight")

    d = load_sections_json()
    fps = int(d["fps"])
    by_id = {s["id"]: s for s in d["sections"]}

    for sid, sec in by_id.items():
        seq_path = P.section_seq_game(sid)
        seq = unreal.EditorAssetLibrary.load_asset(seq_path)
        if seq is None:
            unreal.log_warning("[FIXSEC] 缺 %s, 跳过" % seq_path)
            continue
        # 清旧绑定 (含手工修复遗留的 CameraComponent 等)
        for b in list(SEQX.get_bindings(seq)):
            for t in list(b.get_tracks()):
                b.remove_track(t)
            try:
                SEQX.remove_binding(seq, b)
            except Exception:
                try:
                    unreal.MovieSceneSequenceExtensions.remove_possessable(seq, b)
                except Exception:
                    unreal.log_warning("[FIXSEC] 绑定 %r 未能移除 (无害, 渲染不受影响)"
                                       % b.get_name())
        # 绑定当前关卡里的演员与相机 (与手工修复一致)
        lb = possess(seq, lanruo, "LanRuo")
        cam = cams.get(sec.get("cam"), cams["MV_Cam_Wide"])
        cb = possess(seq, cam, sec.get("cam") or "MV_Cam_Wide")
        # 相机剪辑轨: 该段全程
        cuts = SEQX.find_tracks_by_type(seq, unreal.MovieSceneCameraCutTrack)
        track = cuts[0] if cuts else SEQX.add_track(seq, unreal.MovieSceneCameraCutTrack)
        for s in list(TRKX.get_sections(track)):
            try:
                TRKX.remove_section(track, s)
            except Exception:
                pass
        sec_obj = TRKX.add_section(track)
        f0, f1 = sec["start"] * fps, sec["end"] * fps
        unreal.MovieSceneSectionExtensions.set_range(sec_obj, f0, f1)
        bid = SEQX.get_binding_id(seq, cb)
        sec_obj.set_editor_property("camera_binding_id", bid)
        # 灯光: 序列驱动 MV_KeyLight (温度/强度关键帧, 段落灯光随时间变化)
        preset = _preset(sec.get("light"))
        if preset and keylight is not None:
            drive_light(seq, keylight, f0, preset[0], 8.0 * preset[1])
        unreal.EditorAssetLibrary.save_asset(seq_path, only_if_is_dirty=False)
        unreal.log("[FIXSEC] %s done (cut %d-%d -> %s)" % (sid, f0, f1, sec.get("cam")))
    unreal.log("[FIXSEC] 全部完成, 请 Ctrl+S 保存关卡")

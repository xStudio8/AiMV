# -*- coding: utf-8 -*-
"""把 camera_lock.json 的机位变换应用到舞台关卡里的 MV_Cam_* 相机并保存关卡。

用途：UE 内独立小步（commandlet），不跑完整 handoff 装配管线。
用法：
    UnrealEditor-Cmd.exe <uproject> -run=pythonscript -script=<项目>/Scripts/MV/ue/apply_camera_lock.py
入口读环境变量 MV_SONG_ID（默认 "rainbow"），读 config/<song_id>/camera_lock.json 的
shots[i] 顶层 loc/rot/fov（旧 transform 仅作回退，UE 单位与坐标系不变），按 shot.camera 的
actor label 匹配关卡里的 CineCameraActor 应用 transform，最后保存舞台关卡。
"""
import json
import math
import os
import sys

_SETUP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SETUP not in sys.path:
    sys.path.insert(0, _SETUP)

import unreal

from ue.camera_config import shot_transform

CAMERA_LABELS = ("MV_Cam_Wide", "MV_Cam_Side", "MV_Cam_Close", "MV_Cam_High")


def _log(msg):
    unreal.log("[CamApply] %s" % msg)


def _err(msg):
    unreal.log_warning("[CamApply] %s" % msg)


def load_stage_for_bindings(stage_map):
    """复用 ue/pipeline.py load_stage_for_bindings 的加载逻辑：失败必须显性失败。"""
    if not stage_map:
        raise RuntimeError("缺少舞台关卡路径 (STAGE_MAP)")
    if not unreal.EditorAssetLibrary.does_asset_exist(stage_map):
        raise RuntimeError("舞台关卡不存在: %s（请先从官方模板生成）" % stage_map)
    try:
        subsystem = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
        ok = bool(subsystem.load_level(stage_map))
    except Exception:
        ok = bool(unreal.EditorLevelLibrary.load_level(stage_map))
    if not ok:
        raise RuntimeError("舞台关卡加载失败: %s" % stage_map)
    return stage_map


def collect_cameras():
    """关卡里 label 匹配的 CineCameraActor → {label: actor}。"""
    found = {}
    editor = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
    world = editor.get_editor_world()
    for actor in unreal.ActorIterator(world, unreal.CineCameraActor):
        label = actor.get_actor_label()
        if label in CAMERA_LABELS:
            found[label] = actor
    return found


def apply_fov(camera_actor, fov):
    """FOV 原样透传：优先 horizontal_fov_override，失败则按默认传感器宽度换算焦距。"""
    comp = camera_actor.get_cine_camera_component()
    try:
        comp.lens_settings.horizontal_fov_override = float(fov)
        return
    except Exception:
        pass
    sensor_width = float(comp.filmback.sensor_width or 36.0)
    focal = 0.5 * sensor_width / math.tan(math.radians(float(fov)) / 2.0)
    comp.current_focal_length = focal


def export_mode(song_id):
    """MV_CAM_EXPORT=1：从关卡读 MV_Cam_* transform → 回写 camera_lock.json。"""
    editor = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
    stage_map = "/Game/MV/Maps/MV_Stage_%s" % song_id
    _log("加载舞台关卡: %s" % stage_map)
    load_stage_for_bindings(stage_map)
    world = editor.get_editor_world()
    cameras = {}
    for actor in unreal.ActorIterator(world, unreal.CineCameraActor):
        label = actor.get_actor_label()
        if label in CAMERA_LABELS:
            cameras[label] = actor
    if not cameras:
        raise RuntimeError("当前关卡没有匹配的 MV_Cam_* 相机 actor")

    lock_path = os.path.join(_SETUP, "config", song_id, "camera_lock.json")
    with open(lock_path, encoding="utf-8") as f:
        lock = json.load(f)
    wide_updated = []
    for shot in lock.get("shots") or []:
        label = shot.get("camera")
        if label not in cameras:
            continue
        actor = cameras[label]
        loc = actor.get_actor_location()
        rot = actor.get_actor_rotation()
        tr = {"loc": [loc.x, loc.y, loc.z],
              "rot": [rot.pitch, rot.yaw, rot.roll]}
        comp = actor.get_cine_camera_component()
        fov = None
        try:
            fov = float(comp.lens_settings.horizontal_fov_override)
        except Exception:
            pass
        if not fov or fov <= 0:
            fov = 2 * math.degrees(math.atan(
                0.5 * float(comp.filmback.sensor_width) /
                float(comp.current_focal_length)))
        shot["loc"], shot["rot"], shot["fov"] = tr["loc"], tr["rot"], fov
        if "transform" in shot:
            shot["transform"].update(tr)
            shot["transform"]["fov"] = fov
        if label == "MV_Cam_Wide":
            wide_updated.append(shot.get("id"))
    lock["dirty"] = True
    with open(lock_path, "w", encoding="utf-8") as f:
        json.dump(lock, f, ensure_ascii=False, indent=2)
    _log("已回写 %s（Wide 段: %s）" % (lock_path, wide_updated))
    return 0


def main():
    song_id = os.environ.get("MV_SONG_ID") or "rainbow"
    if str(os.environ.get("MV_CAM_EXPORT", "")).strip().lower() in ("1", "true", "yes"):
        return export_mode(song_id)
    lock_path = os.path.join(_SETUP, "config", song_id, "camera_lock.json")
    with open(lock_path, encoding="utf-8") as f:
        lock = json.load(f)
    shots = lock.get("shots") or []
    if not shots:
        raise RuntimeError("camera_lock.json 无 shots: %s" % lock_path)
    _log("song=%s shots=%d (%s)" % (song_id, len(shots), lock_path))

    # 舞台地图：config/<song_id>/layout.json 的 stage_map_path，回退 MV_Stage_rainbow
    stage_map = None
    layout_path = os.path.join(_SETUP, "config", song_id, "layout.json")
    if os.path.isfile(layout_path):
        with open(layout_path, encoding="utf-8") as f:
            stage_map = json.load(f).get("stage_map_path")
    stage_map = stage_map or "/Game/MV/Maps/MV_Stage_%s" % song_id
    _log("stage_map=%s" % stage_map)
    load_stage_for_bindings(stage_map)

    cameras = collect_cameras()
    missing = [label for label in CAMERA_LABELS if label not in cameras]
    if missing:
        raise RuntimeError("关卡缺相机 actor: %s（已找到: %s）"
                           % (missing, sorted(cameras)))

    applied = 0
    for shot in shots:
        label = shot.get("camera")
        if label not in cameras:
            _err("shot %r 的相机 %r 不在关卡，跳过" % (shot.get("id"), label))
            continue
        loc, rot, fov = shot_transform(shot)
        actor = cameras[label]
        loc_v = unreal.Vector(float(loc[0]), float(loc[1]), float(loc[2]))
        # UE Python 的 Rotator 位置参数顺序是 (roll, pitch, yaw)，必须用关键字传参
        rot_v = unreal.Rotator(roll=float(rot[2]), pitch=float(rot[0]),
                               yaw=float(rot[1]))
        actor.set_actor_location_and_rotation(loc_v, rot_v, False, False)
        apply_fov(actor, fov)
        applied += 1
        _log("%s <- shot %r loc=%s rot=%s fov=%s"
             % (label, shot.get("id"), tuple(loc), tuple(rot), fov))

    if applied == 0:
        raise RuntimeError("没有任何相机被应用（shots=%d）" % len(shots))

    editor = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
    if not unreal.EditorLoadingAndSavingUtils.save_map(editor.get_editor_world(), stage_map):
        # save_map 失败时回退资产库保存
        unreal.EditorAssetLibrary.save_asset(stage_map, only_if_is_dirty=False)
    _log("关卡已保存: %s（应用 %d 个机位）" % (stage_map, applied))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        _err("失败: %r" % exc)
        sys.exit(1)

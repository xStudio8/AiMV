# -*- coding: utf-8 -*-
"""
MV 工程自动搭建脚本 v2 (VirtualStudio -> MMD 音乐 MV 工程)
功能:
  1. 创建 /Game/MV 目录结构
  2. 复制摄影棚地图 -> /Game/MV/Maps/MV_Stage
  3. 在舞台上布置 4 台电影相机
  4. 导入 LanYing 角色 FBX + 贴图 (尽力而为)
  5. 创建 MV_Master 主序列: 音乐轨(挂彩虹节拍音频) + 相机剪辑轨(4机位分镜)
  6. 生成白膜预演场景 MV_Stage_Block (地面/灯光/4机位, 供摇头预演与 previz 出片)
运行方式:
  命令行: UnrealEditor-Cmd.exe <uproject> -run=pythonscript -script="<本文件>" -nullrhi -unattended -nopause
  单步:   设环境变量 MV_SETUP_ONLY=<步骤名> 只跑该步 (如 "ensure previz scene")
  编辑器: 在 Output Log 输入  py "<本文件>"
"""

import os
import sys
import traceback

_HERE = os.path.dirname(os.path.abspath(__file__))
_MV_ROOT = os.path.dirname(os.path.dirname(_HERE))
if _MV_ROOT not in sys.path:
    sys.path.insert(0, _MV_ROOT)
from mv_paths import scene, stage_map_for  # noqa: E402

import unreal

from workflow._runner.ue_helpers import log  # noqa: E402
from workflow.s01_preprod import build as _s01  # noqa: E402
from workflow.s02_model import build as _s02  # noqa: E402
from workflow.s05_set import build as _s05  # noqa: E402
from pipelines import build as _pipe  # noqa: E402
from pipelines.build import MASTER_SEQ_PATH  # noqa: E402

BLOCK_MAP = scene("block")
STAGE_MAP = stage_map_for(os.environ.get("MV_SONG_ID") or None)

STAGE_CENTER = unreal.Vector(0.0, 0.0, 150.0)
CAMERAS = [
    ("MV_Cam_Wide",  (450.0, 0.0, 170.0),   24.0),
    ("MV_Cam_Close", (260.0, 140.0, 165.0), 50.0),
    ("MV_Cam_Side",  (-80.0, -520.0, 175.0), 35.0),
    ("MV_Cam_High",  (600.0, -450.0, 350.0), 35.0),
]

RESULTS = []
STEPS = []


def step(name):
    def deco(fn):
        def wrapped(*a, **kw):
            try:
                r = fn(*a, **kw)
                RESULTS.append((name, True, "OK"))
                return r
            except Exception:
                log("STEP FAILED: %s" % name)
                traceback.print_exc()
                RESULTS.append((name, False, "see log above"))
                return None
        wrapped.step_name = name
        STEPS.append(wrapped)
        return wrapped
    return deco


@step("save unsaved work")
def save_unsaved_work():
    try:
        worlds = unreal.EditorLoadingAndSavingUtils.get_dirty_worlds()
        if len(worlds) > 0:
            log("found %d unsaved level(s), auto-saving" % len(worlds))
            unreal.EditorLoadingAndSavingUtils.save_dirty_packages(True, True)
    except Exception:
        log("warn: dirty-world check skipped")
    return True


@step("create folders")
def make_folders(*a, **kw):
    return _s01.make_folders(*a, **kw)


@step("duplicate stage map")
def duplicate_stage(*a, **kw):
    return _s05.duplicate_stage(os.environ.get("MV_SONG_ID") or None)


@step("ensure previz scene")
def ensure_block_scene():
    """白膜预演场景: 地面 + 天光/太阳 + 4 机位, 供 6.1 阶段 previz (720p) 用。"""
    if unreal.EditorAssetLibrary.does_asset_exist(BLOCK_MAP):
        log("previz map exists, skip: %s" % BLOCK_MAP)
        return True
    try:
        unreal.EditorLevelLibrary.new_level(BLOCK_MAP)
    except Exception:
        traceback.print_exc()
        unreal.EditorLoadingAndSavingUtils.new_blank_map(BLOCK_MAP)
    if not unreal.EditorAssetLibrary.does_asset_exist(BLOCK_MAP):
        raise RuntimeError("无法创建白膜预演场景: %s" % BLOCK_MAP)
    actor_sub = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    plane = unreal.EditorAssetLibrary.load_asset("/Engine/BasicShapes/Plane")
    ground = actor_sub.spawn_actor_from_class(
        unreal.StaticMeshActor, unreal.Vector(0.0, 0.0, 0.0),
        unreal.Rotator(0.0, 0.0, 0.0))
    if ground and plane:
        try:
            ground.static_mesh_component.set_editor_property("static_mesh", plane)
            ground.set_actor_scale3d(unreal.Vector(100.0, 100.0, 1.0))
        except Exception:
            traceback.print_exc()
    actor_sub.spawn_actor_from_class(
        unreal.DirectionalLight, unreal.Vector(0.0, 0.0, 600.0),
        unreal.Rotator(-45.0, 0.0, 30.0))
    actor_sub.spawn_actor_from_class(
        unreal.SkyLight, unreal.Vector(0.0, 0.0, 400.0),
        unreal.Rotator(0.0, 0.0, 0.0))
    actor_sub.spawn_actor_from_class(
        unreal.SkyAtmosphere, unreal.Vector(0.0, 0.0, 0.0),
        unreal.Rotator(0.0, 0.0, 0.0))
    for name, (x, y, z), focal in CAMERAS:
        loc = unreal.Vector(x, y, z)
        rot = unreal.MathLibrary.find_look_at_rotation(loc, STAGE_CENTER)
        cam = actor_sub.spawn_actor_from_class(unreal.CineCameraActor, loc, rot)
        if not cam:
            raise RuntimeError("failed to spawn %s" % name)
        cam.set_actor_label(name)
        comp = cam.get_cine_camera_component()
        if comp:
            try:
                comp.set_editor_property("current_focal_length", float(focal))
            except Exception:
                pass
    if not unreal.EditorLevelLibrary.save_current_level():
        raise RuntimeError("白膜预演场景保存失败: %s" % BLOCK_MAP)
    log("previz scene ready: %s (%d cams)" % (BLOCK_MAP, len(CAMERAS)))
    return True


@step("load stage map & spawn cameras")
def load_stage_and_spawn_cameras():
    world = unreal.EditorLoadingAndSavingUtils.load_map(STAGE_MAP)
    log("loaded world: %s" % world.get_name())

    actor_sub = None
    try:
        actor_sub = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    except Exception:
        pass

    def all_actors():
        if actor_sub:
            return actor_sub.get_all_level_actors()
        return unreal.EditorLevelLibrary.get_all_level_actors()

    labels = set(a.get_actor_label() for a in all_actors())
    spawned = []
    for name, (x, y, z), focal in CAMERAS:
        if name in labels:
            log("camera %s exists, skip" % name)
            spawned.append(name)
            continue
        loc = unreal.Vector(x, y, z)
        rot = unreal.MathLibrary.find_look_at_rotation(loc, STAGE_CENTER)
        if actor_sub:
            cam = actor_sub.spawn_actor_from_class(unreal.CineCameraActor, loc, rot)
        else:
            cam = unreal.EditorLevelLibrary.spawn_actor_from_class(
                unreal.CineCameraActor, loc, rot)
        if not cam:
            raise RuntimeError("failed to spawn %s" % name)
        cam.set_actor_label(name)
        comp = cam.get_cine_camera_component()
        if comp:
            try:
                comp.set_editor_property("current_focal_length", float(focal))
            except Exception:
                pass
        spawned.append(name)
        log("spawned camera: %s focal=%smm" % (name, focal))
    if not unreal.EditorAssetLibrary.save_asset(STAGE_MAP, only_if_is_dirty=False):
        raise RuntimeError("舞台关卡保存失败: %s" % STAGE_MAP)
    log("saved stage map: %s" % STAGE_MAP)
    return spawned


@step("import LanYing textures")
def import_textures(*a, **kw):
    return _s02.import_textures(*a, **kw)


@step("import LanYing FBX")
def import_fbx(*a, **kw):
    return _s02.import_fbx(*a, **kw)


@step("wire music & build master sequence")
def build_master_sequence(*a, **kw):
    return _pipe.build_master_sequence(*a, **kw)


@step("save everything")
def save_all(seq):
    try:
        unreal.EditorAssetLibrary.save_asset(MASTER_SEQ_PATH, only_if_is_dirty=False)
        log("saved %s" % MASTER_SEQ_PATH)
    except Exception:
        traceback.print_exc()
    try:
        unreal.EditorLoadingAndSavingUtils.save_dirty_packages(True, True)
        log("saved map + imported packages")
    except Exception:
        traceback.print_exc()


def main(only=None):
    log("=" * 60)
    log("MV project setup v2 start")
    if only:
        log("single step: %s" % only)
    for fn in STEPS:
        if only is None or fn.step_name == only:
            fn()
    if only is None:
        seq = build_master_sequence()
        if seq:
            save_all(seq)
    log("-" * 60)
    log("SUMMARY:")
    for name, ok_, info in RESULTS:
        log("  [%s] %s (%s)" % ("OK " if ok_ else "ERR", name, info))
    log("MV project setup done.")
    log("=" * 60)


main(os.environ.get("MV_SETUP_ONLY") or None)

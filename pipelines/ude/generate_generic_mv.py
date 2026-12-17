# -*- coding: utf-8 -*-
"""UDE 通用音乐 MV 生成器（离线，不调用官方 AI / MVNT 云）

流程:
  1. 打开 MV_Stage
  2. 生成通用 UDE 数据: MusicBars(小节网格) + MotionBlocks(舞蹈片段)
  3. 创建/复用 /Game/UDE 下的 LevelSequence
  4. 按音乐长度定序列长度
  5. LanRuo 上台 + 绑进序列 + 舞蹈动画轨
  6. 4 台 MV_Cam_* 机位按等分时长切镜
  7. 挂音乐轨 + 保存

配置: 与脚本同目录的 generic_mv.json（可选，字段覆盖下面的 CONFIG）
运行: Scripts/MV/pipelines/ude/run_generic_mv.ps1（先关闭 GUI 编辑器）
产物: /Game/UDE/Data/DT_UDE_MusicBars, DT_UDE_MotionBlocks
      /Game/UDE/MV_Generic/MV_UDE_Generic
报告: Saved/MV/Log/<YYYYMMDD>/UDE_GenericMV_result.txt
"""

import json
import math
import os
import sys

import unreal

HERE = os.path.dirname(os.path.abspath(__file__))
MV_SETUP = os.path.dirname(os.path.dirname(HERE))
if MV_SETUP not in sys.path:
    sys.path.insert(0, MV_SETUP)

from mv_common import (SEQX, TRKX, add_anim_track, add_camera_cut_section,
                       add_music_track, align_length, bind_character,
                       clear_anim_tracks, ensure_master, env_check, finish,
                       load_asset_safe, load_level, log, possess_binding,
                       record_error, save_all, set_tag, spawn_character,
                       step, steps_failed, verify_assets)

EAL = unreal.EditorAssetLibrary
DATA_DIR = "/Game/UDE/Data"

CONFIG = {
    "MV_NAME": "MV_Generic",
    "STAGE_MAP": "/Game/MV/Maps/MV_Stage",
    "MASTER_SEQ": "/Game/UDE/MV_Generic/MV_UDE_Generic",
    "CHAR_MESH": "/Game/Characters/NPR/LanRuo/lanruo_Apose",
    "DANCE_ANIM": "/Game/Characters/NPR/VMD/侠客行-all_bone_anim",
    "MUSIC": "/Game/MV/Music/彩虹节拍音频",
    "ACTOR_LABEL": "LanRuo",
    "SPAWN_LOC": (0.0, 0.0, 0.0),
    "SPAWN_YAW": 0.0,
    "FPS": 30,
    "BPM": 128,
    "CAMERAS": [
        ("MV_Cam_Wide", (450.0, 0.0, 170.0)),
        ("MV_Cam_Close", (260.0, 140.0, 165.0)),
        ("MV_Cam_Side", (-80.0, -520.0, 175.0)),
        ("MV_Cam_High", (600.0, -450.0, 350.0)),
    ],
}

CFG_FILE = os.path.join(HERE, "generic_mv.json")
if os.path.isfile(CFG_FILE):
    with open(CFG_FILE, "r", encoding="utf-8") as f:
        CONFIG.update(json.load(f))


def _create_table(name, struct_path, rows):
    """创建/复用 DataTable 并用 JSON 重填（同目录空表，幂等）。

    UE 5.8 的 JSON 导入格式是行对象数组，行名放在 "Name" 字段。
    """
    path = "%s/%s" % (DATA_DIR, name)
    if EAL.does_asset_exist(path):
        table = load_asset_safe(path, name)
    else:
        EAL.make_directory(DATA_DIR)
        struct = unreal.load_object(None, struct_path)
        if struct is None:
            raise RuntimeError("cannot load row struct %s" % struct_path)
        factory = unreal.DataTableFactory()
        factory.set_editor_property("struct", struct)
        table = unreal.AssetToolsHelpers.get_asset_tools().create_asset(
            name, DATA_DIR, unreal.DataTable, factory)
        if table is None:
            raise RuntimeError("create DataTable failed: %s" % path)
    if hasattr(table, "empty_table"):
        table.empty_table()
    payload = []
    for row_name, values in rows.items():
        row = {"Name": row_name}
        row.update(values)
        payload.append(row)
    if not unreal.DataTableFunctionLibrary.fill_data_table_from_json_string(
            table, json.dumps(payload, ensure_ascii=False)):
        raise RuntimeError("fill DataTable failed: %s" % path)
    EAL.save_asset(path, only_if_is_dirty=False)
    log("data table %s rows=%d" % (path, len(payload)))
    return path


@step("build generic UDE data")
def build_generic_data(cfg):
    snd = load_asset_safe(cfg["MUSIC"], "音乐")
    dur = float(snd.get_editor_property("duration"))
    fps = int(cfg["FPS"])
    bpm = int(cfg["BPM"])
    bar_sec = 240.0 / bpm  # 4/4 小节
    count = int(math.ceil(dur / bar_sec))
    bars = {}
    for i in range(count):
        t0, t1 = i * bar_sec, min((i + 1) * bar_sec, dur)
        bars["Bar_%03d" % i] = {
            "SongId": cfg["MV_NAME"],
            "BarIndex": i,
            "StartTime": t0,
            "EndTime": t1,
            "StartFrame": int(round(t0 * fps)),
            "EndFrame": int(round(t1 * fps)),
            "BPM": bpm,
            "StyleId1": "Dance",
            "StyleId2": "Pop",
        }
    _create_table("DT_UDE_MusicBars",
                  "/Script/UnrealDanceEditor.MusicBarRow", bars)

    anim = load_asset_safe(cfg["DANCE_ANIM"], "舞蹈")
    motions = {
        "Dance_000": {
            "SongId": cfg["MV_NAME"],
            "BarIndex": 0,
            "AssetPath": anim.get_path_name(),
            "DisplayName": anim.get_name(),
            "BPM": bpm,
            "StyleId1": "Dance",
            "StyleId2": "Pop",
        },
    }
    _create_table("DT_UDE_MotionBlocks",
                  "/Script/UnrealDanceEditor.MotionBlockRow", motions)
    return True


def _assert_skeleton_match(cfg):
    mesh = load_asset_safe(cfg["CHAR_MESH"], "角色网格")
    anim = load_asset_safe(cfg["DANCE_ANIM"], "舞蹈")
    want = mesh.get_editor_property("skeleton").get_path_name()
    got = anim.get_editor_property("skeleton").get_path_name()
    if want != got:
        raise RuntimeError(
            "骨架不匹配: 动画 %s, 模型 %s; 请先重定向到模型骨架" % (got, want))
    log("skeleton OK: %s" % want)


def _ensure_camera(name, loc):
    world = unreal.get_editor_subsystem(
        unreal.UnrealEditorSubsystem).get_editor_world()
    for a in unreal.GameplayStatics.get_all_actors_of_class(
            world, unreal.Actor):
        if a.get_actor_label() == name:
            return a
    rot = unreal.MathLibrary.find_look_at_rotation(
        unreal.Vector(*loc), unreal.Vector(0.0, 0.0, 150.0))
    cam = unreal.EditorLevelLibrary.spawn_actor_from_class(
        unreal.CineCameraActor, unreal.Vector(*loc), rot)
    if cam is None:
        raise RuntimeError("spawn camera failed: %s" % name)
    cam.set_actor_label(name)
    log("camera spawned: %s" % name)
    return cam


@step("build generic MV sequence")
def build_sequence(cfg):
    if not load_level(cfg["STAGE_MAP"]):
        raise RuntimeError("load stage failed: %s" % cfg["STAGE_MAP"])
    seq = ensure_master(cfg)
    if not align_length(cfg, seq):
        raise RuntimeError("align_length failed (缺音乐)")

    actor = spawn_character(cfg)
    binding = bind_character(cfg, seq, actor)

    _assert_skeleton_match(cfg)
    clear_anim_tracks(binding)
    add_anim_track(cfg, seq, binding, cfg["DANCE_ANIM"], "Dance")

    total = SEQX.get_playback_end(seq)
    cams = cfg["CAMERAS"]
    step_frames = total // len(cams)
    f0 = 0
    for i, item in enumerate(cams):
        name, loc = item[0], item[1]
        f1 = total if i == len(cams) - 1 else f0 + step_frames
        cam = _ensure_camera(name, loc)
        cam_binding = possess_binding(seq, cam, name)
        add_camera_cut_section(seq, cam_binding, f0, f1, clear=(i == 0))
        f0 = f1

    if not add_music_track(cfg, seq):
        raise RuntimeError("music track bind failed")
    save_all(cfg)
    log("sequence ready: %s (%d frames)" % (cfg["MASTER_SEQ"], total))
    return True


def main():
    set_tag("UDE_GenericMV")
    log("=" * 60)
    log("UDE generic MV start: %s" % CONFIG["MV_NAME"])
    try:
        raw_min = os.environ.get("MV_MIN_COMMIT_GB", "2.5")
        try:
            min_commit = float(raw_min)
        except (TypeError, ValueError):
            raise RuntimeError("MV_MIN_COMMIT_GB 必须是数字, 收到 %r" % raw_min)
        if not env_check(min_avail_commit_gb=min_commit):
            raise RuntimeError("可用提交内存不足 %.2f GB" % min_commit)
        verify_assets(CONFIG, ("STAGE_MAP", "CHAR_MESH", "DANCE_ANIM", "MUSIC"), ())
        if steps_failed():
            raise RuntimeError("asset check failed")
        build_generic_data(CONFIG)
        build_sequence(CONFIG)
    except Exception as e:
        record_error(e)
    ok = finish() and not steps_failed()
    log("RESULT %s" % ("PASS" if ok else "FAIL"))
    raise SystemExit(0 if ok else 1)


main()

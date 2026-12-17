# -*- coding: utf-8 -*-
"""歌曲配置桥接：把 config/<song_id>/*.json 转成 UE 原语函数期望的 cfg dict。

模块功能：解析 11 份语义 JSON → setup_lighting/setup_cameras/spawn_character 等原语的入参，
含语义 ID→/Game 资产路径映射；只读不改 JSON，供 commandlet 阶段填装使用。
"""
from __future__ import annotations

import json
import os
import re
import sys

_SETUP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SETUP not in sys.path:
    sys.path.insert(0, _SETUP)

from contract.paths import load_song_config, song_config_dir  # noqa: E402
from ue.camera_config import shot_transform  # noqa: E402

# 语义 → UE 资产路径（官方案例，只读引用，不修改源）
CHAR_ASSETS = {
    # 官方案例实际存在的骨骼网格（原配置里的 MetaHuman Ada 路径在本项目不存在）
    "Ada": "/Game/Characters/Mannequins/Meshes/SKM_Quinn",
    "lead": "/Game/Characters/Mannequins/Meshes/SKM_Quinn",
}
STAGE_PROP_ASSETS = {
    "Stage_Platform": "/Game/Levels/LevelPrototyping/Meshes/SM_Cube",
    "Light_Rig": "/Game/EsportsSample/_ArtistElements/Meshes/SM_LightRig",
}
FX_ASSETS = {
    "NS_StageLightFlare": "/Game/EsportsSample/_ArtistElements/FX/NS_StageLightFlare",
    "NS_SparksCG_B": "/Game/AnimationSample/Assets/VFX/Sparks/NS_SparksCG_B",
}
PRESET_TO_EV = {"red_lantern": -0.2, "cold": -0.5, "neutral": 0.0, "warm": 0.2}


def _num(v, default=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def load(song_id):
    """读 config/<song_id>/ 下的 JSON，返回 {key: dict}；不抛异常。

    缺目录/坏 JSON 不再静默（审计 P1）：以 "__warnings__" 键透传给上层写报告。
    """
    d = song_config_dir(song_id)
    out = {}
    warnings = []
    if not os.path.isdir(d):
        warnings.append("缺歌曲配置目录: %s" % d)
    else:
        for fn in sorted(os.listdir(d)):
            if fn.endswith(".json"):
                try:
                    with open(os.path.join(d, fn), encoding="utf-8") as f:
                        out[fn[:-5]] = json.load(f)
                except Exception as e:
                    warnings.append("%s 解析失败: %r" % (fn, e))
    if warnings:
        out["__warnings__"] = warnings
    return out


def character_cfg(song_id, center=(0, 0, 0)):
    """→ ue.common.spawn_character(cfg) 的 cfg dict。"""
    pack = load(song_id).get("character_pack") or {}
    chars = pack.get("characters") or []
    lead = chars[0] if chars else {}
    mesh = lead.get("meta_human") or ""
    fallback_used = False
    # 无效/不存在路径回退到官方案例网格（Ada 路径在本项目不存在）。
    # 审计 P1: 原查表键 id.lower() 永不命中（CHAR_ASSETS 键是原值），实际永远落 lead；
    # 回退发生时显式留 MESH_FALLBACK 标记供上层报告。
    if (not mesh or not mesh.startswith("/Game/")
            or "/MetaHumanSample/" in mesh or mesh.endswith("/Ada")):
        mesh = CHAR_ASSETS.get(lead.get("id", ""), "") or CHAR_ASSETS.get("lead", "")
        fallback_used = True
    out = {"CHAR_MESH": mesh,
           "SPAWN_LOC": (float(center[0]), float(center[1]), float(center[2])),
           "SPAWN_YAW": 90.0,
           "ACTOR_LABEL": "MV_Lead_" + song_id}
    if fallback_used:
        out["MESH_FALLBACK"] = "CHAR_MESH 回退官方案例网格（配置缺失或路径无效）"
    return out


def lighting_cfg(song_id):
    """→ workflow.s08_light.build.setup_lighting(cfg) 的 cfg dict。"""
    light = load(song_id).get("lighting_config") or {}
    preset = light.get("preset", "neutral")
    key = light.get("directional_light") or {}
    sky = light.get("sky_light") or {}
    fog = light.get("fog") or {}
    rot = key.get("rot") or [-35, 120, 0]
    col = key.get("color") or [1, 1, 1]
    return {"LIGHTING": {
        "enabled": True,
        "key": {"loc": (0, 0, 600), "rot": tuple(_num(x) for x in rot[:3]),
                "intensity": _num(key.get("intensity"), 1.0),
                "color": tuple(_num(x, 1.0) for x in col[:3])},
        "preset": preset,
        "sky_intensity": _num(sky.get("intensity"), 1.0),
        "fog_density": _num(fog.get("density"), 0.02),
        "post_exposure": PRESET_TO_EV.get(preset, 0.0),
    }, "PRESET": preset}


def camera_cfg(song_id, total_frames):
    """→ workflow.s09_camera.build.setup_cameras(cfg, seq, total) 的 cfg dict。"""
    lock = load(song_id).get("camera_lock") or {}
    suno = load(song_id).get("suno_style") or {}
    fps = int(_num(suno.get("fps"), 30))
    cams = []
    for i, shot in enumerate(lock.get("shots") or []):
        loc, rot, fov = shot_transform(shot)
        cams.append({"loc": tuple(_num(x) for x in loc),
                     "yaw": _num(rot[1], 90) if len(rot) > 1 else 90,
                     "focal": _num(fov, 35),
                     "move": False})
    return {"CAMERAS": cams,
            "BPM": _num(suno.get("bpm"), 120),
            "FPS": fps,
            "BEAT_CUT_FRAMES": [],
            "MAX_SHOT_FRAMES": total_frames,
            "SHOTS": lock.get("shots") or []}


def _mv_pipeline():
    """按路径加载执行入口，复用其 PPV_FIELD_MAP 契约（避免同名模块遮蔽）。"""
    import importlib.util
    project = os.path.dirname(os.path.dirname(_SETUP))  # Scripts/MV -> VirtualStudio
    path = os.path.join(project, "Content", "Python", "mv_pipeline", "mv_pipeline.py")
    name = "_mv_pipeline_for_bridge"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def pp_cfg(song_id):
    """→ config_pp.apply() 的扁平 UE 属性 dict；复用 mv_pipeline 的单一映射契约。"""
    cfg_all = load(song_id)
    semantic = {}
    semantic.update(cfg_all.get("color_grade") or {})
    semantic.update(cfg_all.get("pp_settings") or {})
    mapped, skipped = _mv_pipeline().flatten_ppv_fields(semantic)
    return mapped


def fx_list(song_id):
    """→ 可挂点的 VFX 列表 [{asset, label, loc}]。"""
    fx = load(song_id).get("fx_config") or {}
    out = []
    for item in fx.get("fx") or []:
        asset = item.get("asset") or FX_ASSETS.get(item.get("id", ""), "")
        if not asset:
            continue
        out.append({"asset": asset, "label": "MV_FX_" + str(item.get("slot", "X")),
                    "attach": item.get("attach")})
    return out


def music_path(song_id):
    """→ ue.common.add_music_track(cfg) 的 cfg dict；未导入 SoundWave 返回 None。"""
    suno = load(song_id).get("suno_style") or {}
    stem = re.sub(r"[^\w\u4e00-\u9fff]+", "_", os.path.splitext(
        os.path.basename(suno.get("audio_file", song_id)))[0])
    return {"MUSIC": "/Game/MV/Music/" + stem}

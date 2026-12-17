# -*- coding: utf-8 -*-
"""MV_Stage 灯光三件套 + 雾效 + 按段落副歌换色 (P2-1/P2-2)。

用法: 在 GUI 编辑器 Python 控制台执行 (当前关卡 /Game/MV/Maps/MV_Stage):
    import sys; sys.path.append(r"<工程根>\Scripts\MV")
    import _debug._stage_lighting as sl; sl.run()

做的事 (全部幂等):
  1. 补建/调优 MV_KeyLight (暖色 key, 前顶 45 度) / MV_FillLight (柔光) / MV_RimA (青色背光) / MV_RimB (品红背光)
  2. 补建 MV_Fog (ExponentialHeightFog, 体积雾) —— 场景原本没有雾
  3. 逐 SEC_* 段落写灯光关键帧: KeyLight 温度/强度 + 双 rim 强度交叉渐变 (副歌青色高亮, 主歌品红/冷色)
     (rim 换色用 Intensity 交叉渐变而非 RGB Color 轨 —— Sequencer Python 的 Color 轨绑定不稳)

注意: MMDAnime 卡通着色最多采 16 盏、距离 5000cm 内的灯 —— rim 灯按 LanRuo 位置就近摆放。
必须编辑器会话内运行 (possessable 无头不解析, 见教训记录)。跑完 Ctrl+S 保存关卡。
"""
import os
import sys
import json

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import mv_paths as P
import unreal

SEQX = unreal.MovieSceneSequenceExtensions
TRKX = unreal.MovieSceneTrackExtensions

# ---- 灯光配置 ----
KEY_LIGHT = {"label": "MV_KeyLight", "temp": 4500.0, "intensity": 12000.0,
             "outer_cone": 42.0, "inner_cone": 30.0}
FILL_LIGHT = {"label": "MV_FillLight", "temp": 6500.0, "intensity": 3000.0, "radius": 1200.0}
RIM_A = {"label": "MV_RimA", "rgb": (38, 217, 255), "intensity": 9000.0}     # 青色
RIM_B = {"label": "MV_RimB", "rgb": (255, 64, 140), "intensity": 9000.0}     # 品红
FOG = {"label": "MV_Fog", "density": 0.05, "start": 300.0, "volumetric": True}

# 段落灯光方案: key 温度/强度系数 + rim 交叉权重 (a=青色权重, b=品红权重)
SECTION_LIGHT = {
    "cold":    {"key_temp": 8500.0, "key_mul": 0.7, "rim_a": 0.2, "rim_b": 0.5},
    "neutral": {"key_temp": 6500.0, "key_mul": 1.0, "rim_a": 0.4, "rim_b": 0.4},
    "warm":    {"key_temp": 3800.0, "key_mul": 1.4, "rim_a": 1.0, "rim_b": 0.0},
}


def find_label(world, label):
    for a in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.Actor):
        if a.get_actor_label() == label:
            return a
    return None


def stage_center(world):
    lanruo = find_label(world, "LanRuo")
    if lanruo is not None:
        return lanruo.get_actor_location()
    return unreal.Vector(0.0, 0.0, 0.0)


def make_spot(world, label, loc, rot, rgb, intensity, outer, inner):
    actor = find_label(world, label)
    if actor is None:
        actor = unreal.EditorLevelLibrary.spawn_actor_from_class(
            unreal.SpotLight, loc, rot)
        actor.set_actor_label(label)
    comp = actor.get_editor_property("root_component")
    comp.set_editor_property("intensity", intensity)
    comp.set_editor_property("use_temperature", False)
    comp.set_editor_property("light_color",
                             unreal.Color(rgb[0], rgb[1], rgb[2], 255))
    try:
        comp.set_editor_property("outer_cone_angle", outer)
        comp.set_editor_property("inner_cone_angle", inner)
    except Exception as e:
        unreal.log_warning("[STAGELT] %s cone err: %s" % (label, e))
    actor.set_actor_location_and_rotation(loc, rot, False, False)
    unreal.log("[STAGELT] spot ready: %s @(%0.f,%0.f,%0.f)" % (label, loc.x, loc.y, loc.z))
    return actor


def make_point(world, label, loc, temp, intensity, radius):
    actor = find_label(world, label)
    if actor is None:
        actor = unreal.EditorLevelLibrary.spawn_actor_from_class(unreal.PointLight, loc)
        actor.set_actor_label(label)
    comp = actor.get_editor_property("root_component")
    comp.set_editor_property("intensity", intensity)
    comp.set_editor_property("use_temperature", True)
    comp.set_editor_property("temperature", temp)
    comp.set_editor_property("attenuation_radius", radius)
    actor.set_actor_location(loc, False, False)
    unreal.log("[STAGELT] point ready: %s" % label)
    return actor


def make_fog(world):
    actor = find_label(world, FOG["label"])
    if actor is None:
        actor = unreal.EditorLevelLibrary.spawn_actor_from_class(
            unreal.ExponentialHeightFog, unreal.Vector(0, 0, 0))
        actor.set_actor_label(FOG["label"])
    comp = actor.get_editor_property("root_component")
    for prop, val in (("fog_density", FOG["density"]),
                      ("fog_start_distance", FOG["start"]),
                      ("volumetric_fog", FOG["volumetric"]),
                      ("volumetric_fog_scattering_distribution", 0.6),
                      ("volumetric_fog_extinction_scale", 0.5),
                      ("fog_inscattering_luminance", unreal.LinearColor(0.35, 0.4, 0.5, 1.0))):
        try:
            comp.set_editor_property(prop, val)
        except Exception as e:
            unreal.log_warning("[STAGELT] fog.%s 不支持, 跳过: %s" % (prop, e))
    unreal.log("[STAGELT] fog ready (density=%s volumetric=%s)"
               % (FOG["density"], FOG["volumetric"]))
    return actor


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


def key_float_track(seq, binding, prop, path, keys):
    """绑定 float 轨, keys=[(frame, value), ...] 幂等: 找到同属性轨重写段落。"""
    track = None
    for t in binding.get_tracks():
        if t.get_class().get_name() != "MovieSceneFloatTrack":
            continue
        try:
            if unreal.MovieScenePropertyTrackExtensions.get_property_name(t) == prop:
                track = t
                break
        except Exception:
            pass
    if track is None:
        track = binding.add_track(unreal.MovieSceneFloatTrack)
    for s in list(TRKX.get_sections(track)):
        try:
            TRKX.remove_section(track, s)
        except Exception:
            pass
    s = TRKX.add_section(track)
    try:
        unreal.MovieScenePropertyTrackExtensions.set_property_name_and_path(
            track, prop, path)
    except Exception as e:
        unreal.log_warning("[STAGELT] %s property bind err: %s" % (prop, e))
        return False
    chans = unreal.MovieSceneSectionExtensions.get_channels_by_type(
        s, unreal.MovieSceneScriptingFloatChannel)
    if not chans:
        unreal.log_warning("[STAGELT] %s 无 float 通道" % prop)
        return False
    ch = chans[0]
    for fr, val in keys:
        ch.add_key(unreal.FrameNumber(int(fr)), float(val))
    return True


def load_sections():
    with open(P.SECTIONS_JSON, "r", encoding="utf-8") as f:
        return json.load(f)


def run():
    world = unreal.EditorLevelLibrary.get_editor_world()
    unreal.log("[STAGELT] world=%s" % world.get_name())
    if "MV_Stage" not in world.get_path_name():
        unreal.log_error("[STAGELT] 请先加载 /Game/MV/Maps/MV_Stage")
        return

    center = stage_center(world)
    cx, cy, cz = center.x, center.y, center.z

    # ---- 1. 三件套 + 双 rim ----
    # key: 前方上方 45 度打向角色 (相机在 -Y 侧, key 从 -Y+Z 打)
    k_rot = unreal.Rotator(-35.0, 0.0, 0.0)
    make_spot(world, KEY_LIGHT["label"],
              unreal.Vector(cx, cy - 600.0, cz + 800.0), k_rot,
              (255, 230, 204), KEY_LIGHT["intensity"],
              KEY_LIGHT["outer_cone"], KEY_LIGHT["inner_cone"])
    # fill: 正面柔光
    make_point(world, FILL_LIGHT["label"],
               unreal.Vector(cx, cy - 900.0, cz + 300.0),
               FILL_LIGHT["temp"], FILL_LIGHT["intensity"], FILL_LIGHT["radius"])
    # rim A/B: 角色后方左右两侧, 逆光勾勒轮廓 (青色左后, 品红右后)
    make_spot(world, RIM_A["label"],
              unreal.Vector(cx - 500.0, cy + 500.0, cz + 700.0),
              unreal.Rotator(-40.0, 135.0, 0.0),
              RIM_A["rgb"], RIM_A["intensity"], 25.0, 15.0)
    make_spot(world, RIM_B["label"],
              unreal.Vector(cx + 500.0, cy + 500.0, cz + 700.0),
              unreal.Rotator(-40.0, -135.0, 0.0),
              RIM_B["rgb"], RIM_B["intensity"], 25.0, 15.0)
    make_fog(world)
    keylight = find_label(world, KEY_LIGHT["label"])
    rim_a = find_label(world, RIM_A["label"])
    rim_b = find_label(world, RIM_B["label"])

    # ---- 2. 逐 SEC_* 写灯光关键帧 ----
    d = load_sections()
    by_id = {s["id"]: s for s in d["sections"]}
    ok_sections = 0
    for sid, sec in by_id.items():
        seq_path = P.section_seq_game(sid)
        seq = unreal.EditorAssetLibrary.load_asset(seq_path)
        if seq is None:
            unreal.log_warning("[STAGELT] 缺 %s, 跳过" % seq_path)
            continue
        # SEC_* 内部时间轴从 0 开始, 必须用段本地播放范围; 绝对帧会落到播放范围外,
        # 灯光关键帧因此从不参与渲染 —— 这是"灯光轨写了却看不出换色"的根因。
        f0, f1 = SEQX.get_playback_start(seq), SEQX.get_playback_end(seq)
        plan = SECTION_LIGHT.get(sec.get("light"), SECTION_LIGHT["neutral"])
        # key 灯: 温度 + 强度 (首尾各一帧, 段间自然过渡)
        kb = possess(seq, keylight, KEY_LIGHT["label"])
        key_float_track(seq, kb, "Temperature", "LightComponent.Temperature",
                        [(f0, plan["key_temp"]), (f1, plan["key_temp"])])
        key_float_track(seq, kb, "Intensity", "LightComponent.Intensity",
                        [(f0, KEY_LIGHT["intensity"] * plan["key_mul"]),
                         (f1, KEY_LIGHT["intensity"] * plan["key_mul"])])
        # 双 rim 交叉渐变: 段首段尾同值, 相邻段落间由 Sequencer 线性插值完成"换色"
        ab = possess(seq, rim_a, RIM_A["label"])
        key_float_track(seq, ab, "Intensity", "LightComponent.Intensity",
                        [(f0, RIM_A["intensity"] * plan["rim_a"]),
                         (f1, RIM_A["intensity"] * plan["rim_a"])])
        bb = possess(seq, rim_b, RIM_B["label"])
        key_float_track(seq, bb, "Intensity", "LightComponent.Intensity",
                        [(f0, RIM_B["intensity"] * plan["rim_b"]),
                         (f1, RIM_B["intensity"] * plan["rim_b"])])
        unreal.EditorAssetLibrary.save_asset(seq_path, only_if_is_dirty=False)
        ok_sections += 1
        unreal.log("[STAGELT] %s done (light=%s rimA=%0.2f rimB=%0.2f)"
                   % (sid, sec.get("light"), plan["rim_a"], plan["rim_b"]))

    unreal.log("[STAGELT] 完成: 三件套+双rim+雾 就绪, 灯光轨写入 %d/%d 段"
               % (ok_sections, len(by_id)))
    unreal.log("[STAGELT] 请 Ctrl+S 保存关卡; 在 Sequencer 预览确认副歌青色/主歌品红氛围")

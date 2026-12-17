# -*- coding: utf-8 -*-
"""节拍驱动特效/灯光强度 (Phase C3) —— MV_AtmosDust 缩放 + MV_KeyLight 强度。

用法: 在 GUI 编辑器 Python 控制台执行 (当前关卡 /Game/MV/Maps/MV_Stage):
    import sys; sys.path.append(r"<工程根>\Scripts\MV")
    import _debug._audio_driver_editor as ad; ad.run()

离线节拍表方案 (不解码音频, 不用 AudioSynesthesia 运行时):
  - 读 suno/examples/sections.json; 有 beats.beats (拍点帧号) 则用之,
    否则按 bpm/fps 均匀网格生成拍点 (frame_interval = fps*60/bpm)。
  - 强度规则: 每小节第 1 拍 = 1.0, 其余拍 = 0.6;
    所在段落 light == "warm" 整段 x1.5, 其余 x0.8 (最终 clamp 到 [0,1.5])。

写入主序列 /Game/MV/Sequences/彩虹节拍/MV_Master_Fritia (幂等, 清旧轨重建):
  - MV_AtmosDust : MovieScene3DTransformTrack, Scale 通道每拍一帧, 强度→Scale 0.8~1.4
  - MV_KeyLight  : Intensity 的 MovieSceneFloatTrack 每拍一帧, 强度→8000~14000

必须编辑器会话内运行 (possessable 无头不解析, 见教训记录)。跑完 Ctrl+S 保存。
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

# ---- 目标 Actor 标签 ----
DUST_LABEL = "MV_AtmosDust"
KEY_LABEL = "MV_KeyLight"

# ---- 强度→参数映射 ----
SCALE_MIN, SCALE_MAX = 0.8, 1.4       # Dust Scale 范围
LIGHT_MIN, LIGHT_MAX = 8000.0, 14000.0  # KeyLight Intensity 范围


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


def build_beats(d):
    """返回 ([(frame, strength), ...], step)。委托 contract/beats 纯模块 (唯一实现)。"""
    from contract.beats import build_beats as _impl
    out, step = _impl(d)
    return out, step


def clear_tracks(binding, track_cls_name):
    """幂等: 删掉绑定上该类型名的全部旧轨 (track_cls_name 为类名字符串)。"""
    for t in list(binding.get_tracks()):
        if t.get_class().get_name() == track_cls_name:
            try:
                binding.remove_track(t)
            except Exception as e:
                # TODO(5.8 API 不确定处): 某些版本删除轨的接口在
                # MovieSceneBindingExtensions 上而非 binding 对象方法, 失败时降级只清 section
                unreal.log_warning("[AUDIODRV] remove_track err: %s" % e)
                for s in list(TRKX.get_sections(t)):
                    try:
                        TRKX.remove_section(t, s)
                    except Exception:
                        pass


def write_transform_scale(seq, binding, keys):
    """Dust: MovieScene3DTransformTrack, Scale 通道每拍一帧 (Location/Rotation 留空)。

    通道顺序: Location 3 + Rotation 3 + Scale 3, 共 9 个通道。
    """
    clear_tracks(binding, "MovieScene3DTransformTrack")
    track = binding.add_track(unreal.MovieScene3DTransformTrack)
    sec = TRKX.add_section(track)
    # 5.8: Transform section 拆成 9 个 FloatChannel (Location3+Rotation3+Scale3),
    # 取 [6:9] 为 Scale; 若未来版本合并为 VectorChannel 再走 get_channels_by_type 分支。
    chans = unreal.MovieSceneSectionExtensions.get_channels_by_type(
        sec, unreal.MovieSceneScriptingFloatChannel)
    if len(chans) < 9:
        unreal.log_warning("[AUDIODRV] Dust transform float 通道不足: %d (跳过 Dust, "
                           "只保留 KeyLight 节拍)" % len(chans))
        return 0
    n = 0
    for fr, val in keys:
        s = SCALE_MIN + (SCALE_MAX - SCALE_MIN) * min(val, 1.0)
        for ch in chans[6:9]:  # Scale x/y/z
            ch.add_key(unreal.FrameNumber(int(fr)), float(s))
            n += 1
    return n // 3  # 每拍计 1


def write_key_light(seq, binding, keys):
    """KeyLight: Intensity 的 MovieSceneFloatTrack 每拍一帧 (复刻 key_float_track)。"""
    clear_tracks(binding, "MovieSceneFloatTrack")
    track = binding.add_track(unreal.MovieSceneFloatTrack)
    sec = TRKX.add_section(track)
    try:
        unreal.MovieScenePropertyTrackExtensions.set_property_name_and_path(
            track, "Intensity", "LightComponent.Intensity")
    except Exception as e:
        unreal.log_warning("[AUDIODRV] Intensity property bind err: %s" % e)
        return 0
    chans = unreal.MovieSceneSectionExtensions.get_channels_by_type(
        sec, unreal.MovieSceneScriptingFloatChannel)
    if not chans:
        unreal.log_warning("[AUDIODRV] Intensity 无 float 通道")
        return 0
    ch = chans[0]
    n = 0
    for fr, val in keys:
        inten = LIGHT_MIN + (LIGHT_MAX - LIGHT_MIN) * min(val, 1.0)
        ch.add_key(unreal.FrameNumber(int(fr)), float(inten))
        n += 1
    return n


def run():
    world = unreal.EditorLevelLibrary.get_editor_world()
    unreal.log("[AUDIODRV] world=%s" % world.get_name())
    if "MV_Stage" not in world.get_path_name():
        unreal.log_error("[AUDIODRV] 请先加载 /Game/MV/Maps/MV_Stage")
        return

    dust = find_label(world, DUST_LABEL)
    key = find_label(world, KEY_LABEL)
    if dust is None or key is None:
        unreal.log_error("[AUDIODRV] 关卡缺 %s / %s" % (DUST_LABEL, KEY_LABEL))
        return

    with open(P.SECTIONS_JSON, "r", encoding="utf-8") as f:
        d = json.load(f)
    beats, step = build_beats(d)

    seq = unreal.EditorAssetLibrary.load_asset(P.MASTER_FRITIA)
    if seq is None:
        unreal.log_error("[AUDIODRV] 缺 %s" % P.MASTER_FRITIA)
        return

    db = possess(seq, dust, DUST_LABEL)
    kb = possess(seq, key, KEY_LABEL)
    n_dust = write_transform_scale(seq, db, beats)
    n_light = write_key_light(seq, kb, beats)

    unreal.EditorAssetLibrary.save_asset(P.MASTER_FRITIA, only_if_is_dirty=False)

    n_warm = sum(1 for _, v in beats if v >= 1.0)  # 1.0*1.5=1.5, warm 段强拍
    unreal.log("[AUDIODRV] 完成: 节拍表 %d 拍 (step=%d 帧, warm 强拍 %d) | "
               "Dust Scale 关键帧 %d, KeyLight Intensity 关键帧 %d"
               % (len(beats), step, n_warm, n_dust, n_light))
    unreal.log("[AUDIODRV] 请 Ctrl+S 保存关卡")


if __name__ == "__main__":
    run()

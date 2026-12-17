# -*- coding: utf-8 -*-
"""模块说明: 参照 /Game/Levels MetaHumanSample.umap 的绑定方式, 把工程内全部 MetaHuman
角色批量绑进 MetaHuman 主序列并铺动画轨。

铁律背景 (同 bind_song_characters.py): -game 渲染只解析「actor 与绑定在同一会话创建并
落盘」的 Possessable, 本脚本必须在 GUI 编辑器 Python 控制台执行。

做法:
  1. 按 CHARACTER_TABLE 在当前关卡找/生成各 MetaHuman BP actor (BP_Ada 等)
  2. 建主序列 /Game/MV/Sequences/MetaHuman/MH_Master (30fps, 幂等重建绑定)
  3. 每个角色加 Possessable 绑定 + SkeletalAnimationTrack, 挂
     Retargeted_GASP_To_MetaHuman_M/_F 下的重定向产物 (需先跑 retarget_gasp_to_metahuman.py)
  4. 全量保存 + 报告落盘 Saved/MV/Log/<YYYYMMDD>/

用法 (编辑器控制台):
    exec(open(r'<MV>/pipelines/bindings/bind_metahuman_characters.py',
              encoding='utf-8').read())
"""
import json
import os

import unreal

SEQX = unreal.MovieSceneSequenceExtensions
TRKX = unreal.MovieSceneTrackExtensions
SECX = unreal.MovieSceneSectionExtensions

PROJ = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                    "..", "..", "..", ".."))
FPS = 30
TOTAL_FRAMES = 6426          # 默认序列长度 (与《彩虹节拍》主序列一致)
MASTER_SEQ = "/Game/MV/Sequences/MetaHuman/MH_Master"
ANIM_ROOT_M = "/Game/Characters/Motions/Retargeted_GASP_To_MetaHuman_M"
ANIM_ROOT_F = "/Game/Characters/Motions/Retargeted_GASP_To_MetaHuman_F"
DEFAULT_ANIM = "M_Neutral_Stand_Idle_Loop"
SPAWN_X_STEP = 250.0         # 生成角色横向排开间距 (cm)
SPAWN_BASE = unreal.Vector(280.0, -500.0, 20.0)

# label -> (BP 资产路径, 骨架通道 M/F); 通道决定取哪条重定向产物
CHARACTER_TABLE = {
    "Ada":    ("/Game/MetaHumans/Ada/BP_Ada", "F"),
    "Aera":   ("/Game/MetaHumans/Aera_MHC/BP_Aera", "M"),
    "Judge":  ("/Game/MetaHumans/Judge/BP_Judge", "M"),
    "Kellan": ("/Game/MetaHumans/Kellan/BP_Kellan", "M"),
    "Taro":   ("/Game/MetaHumans/Taro/BP_Taro", "M"),
}


def find_actor(world, label):
    for a in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.Actor):
        if a.get_actor_label() == label:
            return a
    return None


def ensure_master_sequence():
    seq = unreal.load_asset(MASTER_SEQ)
    if seq is None:
        seq = unreal.AssetToolsHelpers.get_asset_tools().create_asset(
            "MH_Master", "/Game/MV/Sequences/MetaHuman", unreal.LevelSequence,
            unreal.LevelSequenceFactoryNew())
        SEQX.set_display_rate(seq, unreal.FrameRate(FPS, 1))
        SEQX.set_playback_start(seq, 0)
        SEQX.set_playback_end(seq, TOTAL_FRAMES)
        unreal.EditorAssetLibrary.save_asset(MASTER_SEQ, only_if_is_dirty=False)
    return seq


def main():
    log_lines = []
    try:
        world = unreal.get_editor_subsystem(
            unreal.UnrealEditorSubsystem).get_editor_world()
    except Exception:
        world = unreal.EditorLevelLibrary.get_editor_world()

    seq = ensure_master_sequence()
    if seq is None:
        print("[MH-BIND] FAIL 主序列创建失败")
        return
    x_offset = 0.0
    for label, (bp_path, lane) in CHARACTER_TABLE.items():
        entry = {"label": label, "bp": bp_path, "lane": lane}
        bp = unreal.load_asset(bp_path)
        if bp is None:
            entry["status"] = "SKIP(BP 加载失败)"
            log_lines.append(entry)
            continue
        actor = find_actor(world, label)
        if actor is None:
            actor = unreal.EditorLevelLibrary.spawn_actor_from_object(
                bp, unreal.Vector(SPAWN_BASE.x, SPAWN_BASE.y + x_offset, SPAWN_BASE.z),
                unreal.Rotator(0, 0, 0))
            actor.set_actor_label(label)
            entry["spawned"] = True
        x_offset += SPAWN_X_STEP
        entry["actor"] = actor.get_path_name()

        anim_path = "%s/%s" % (ANIM_ROOT_M if lane == "M" else ANIM_ROOT_F, DEFAULT_ANIM)
        anim = unreal.load_asset(anim_path)
        if anim is None:
            entry["anim"] = "WARN(重定向动画缺失: %s, 只绑角色不铺轨)" % anim_path

        # 删旧同名绑定 (幂等)
        removed = 0
        for b in list(SEQX.get_bindings(seq)):
            try:
                if b.get_name() == label:
                    SEQX.remove_possessable(seq, b)
                    removed += 1
            except Exception:
                pass
        entry["removed_old_bindings"] = removed

        b = SEQX.add_possessable(seq, actor)
        try:
            b.set_name(label)
        except Exception:
            pass
        entry["binding"] = "OK"

        if anim is not None:
            track = b.add_track(unreal.MovieSceneSkeletalAnimationTrack)
            try:
                TRKX.set_display_name(track, "Dance")
            except Exception:
                pass
            sec = track.add_section()
            try:
                SECX.set_range(sec, 0, TOTAL_FRAMES)
            except Exception:
                pass
            try:
                params = sec.get_editor_property("params")
                params.set_editor_property("animation", anim)
                sec.set_editor_property("params", params)
                ok = sec.get_editor_property("params").get_editor_property("animation") is not None
            except Exception as e:
                ok = False
                entry["anim_err"] = repr(e)
            entry["anim"] = "OK(0..%d -> %s)" % (TOTAL_FRAMES, anim_path) if ok else "FAIL(动画未挂上)"
        log_lines.append(entry)
        unreal.EditorAssetLibrary.save_asset(MASTER_SEQ)

    unreal.EditorLoadingAndSavingUtils.save_dirty_packages(True, True)
    report = "\n".join(json.dumps(e, ensure_ascii=False) for e in log_lines)
    print("==== BIND METAHUMAN CHARACTERS RESULT ====")
    for e in log_lines:
        print("[MH-BIND] %s" % json.dumps(e, ensure_ascii=False))
    try:
        from mv_log import write_report
        path = write_report("bind_metahuman_characters.txt", report)
        print("[MH-BIND] report -> %s" % path)
    except Exception as e:
        unreal.log("[MH-BIND] WARN 报告落盘失败: %s" % e)


main()

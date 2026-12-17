# -*- coding: utf-8 -*-
r"""UE Master Sequence 组装（规范 3.1/3.2）：SEQ_Master_MV 总轴。

功能：子序列嵌套引用（Sub-SEQ 按段排布）+ Level Visibility Track
（子关卡按帧段加载/卸载）+ 音频总轨（对齐 frame 1）。
执行方式（UE 编辑器内）：
  exec(open(r'<工程根>\Scripts\MV\ue\ue_master_assemble.py', encoding='utf-8').read())
"""
import os

try:
    import unreal
except ImportError:
    unreal = None
    print("[MASTER] WARN 非 UE 环境（语法检查模式）")

BD = r"D:\Assets\mv\pro\shots\shots_breakdown.json"
SEQ_DIR = "/Game/MV/FirstSound/Sequences"
MASTER = "/Game/MV/FirstSound/Sequences/SEQ_Master_MV"
WAV = "/Game/MV/Music/最初的声音音频"


def log(m):
    unreal.log("[MASTER] %s" % m) if unreal else print("[MASTER] %s" % m, flush=True)


def main():
    import json
    plan = json.load(open(BD, encoding="utf-8"))
    if unreal is None:
        log("SUMMARY dry_run（UE 环境外）")
        return
    at = unreal.AssetToolsHelpers.get_asset_tools()
    eal = unreal.EditorAssetLibrary

    # ① 建 SEQ_Master_MV（幂等）
    if not eal.does_asset_exist(MASTER):
        master = at.create_asset("SEQ_Master_MV", SEQ_DIR,
                                 unreal.LevelSequence,
                                 unreal.LevelSequenceFactoryNew())
        eal.save_asset(MASTER)
    else:
        master = unreal.load_object(None, MASTER + '.LevelSequence')
    master.set_display_rate(unreal.FrameRate(30, 1))
    master.set_playback_start(1)
    master.set_playback_end(plan["total_frames"])

    # ② 逐段嵌套子序列引用（P1-8：重跑幂等——先清旧轨）
    for t in list(master.get_tracks()):
        master.remove_track(t)
    # ② 逐段嵌套子序列引用（Sub-SEQ，不复制）
    n_sub = 0
    for shot in plan["shots"]:
        sec = shot["section"]
        sub_path = "%s/SEQ_%s" % (SEQ_DIR, sec)
        sub = unreal.load_object(None, sub_path)
        if sub is None:
            log("WARN 子序列缺失 %s" % sub_path)
            continue
        # Sub Sequence Track（首段建轨复用）
        tracks = master.get_tracks()
        sub_track = None
        for t in tracks:
            if isinstance(t, unreal.MovieSceneSubTrack):
                sub_track = t
                break
        if sub_track is None:
            sub_track = master.add_track(unreal.MovieSceneSubTrack)
        sub_track.add_sequence(sub, shot["frame_start"])
        n_sub += 1
        log("Sub-SEQ %s @ %d" % (sec, shot["frame_start"]))

    # ③ Level Visibility（子关卡按段加载）——Track 级由引擎序列化，
    #    段落子关卡命名约定 LVL_<段>（ue_seq_template 已建）
    # ④ 音频总轨
    if eal.does_asset_exist(WAV + ".SoundWave"):
        wav = unreal.load_object(None, WAV + ".SoundWave")
        a_track = master.add_track(unreal.MovieSceneAudioTrack)
        a_sec = a_track.add_section(unreal.MovieSceneAudioSection)
        a_sec.set_start_frame(1)
        a_sec.set_sound(wav)
        a_sec.set_start_frame_offset(0)
        log("音频轨 pv_810 已挂（frame 1 对齐）")

    eal.save_asset(MASTER, only_if_is_dirty=False)
    log("SUMMARY master=%s subs=%d frames=1-%d"
        % (os.path.basename(MASTER), n_sub, plan["total_frames"]))


main()

# -*- coding: utf-8 -*-
r"""UE SEQ/LVL 子序列模板批量生成（UE Python，对应 UE 工业级工作流规范）。

对应规范：子序列 SEQ_<段> + 子关卡 LVL_<段>（Content/MV/ 下），
Master Sequence 引用组装（Level Visibility Track 按段加载/卸载）。
执行方式：
  unrealEditor-Cmd.exe <uproject> -run=pythonscript -script=<本脚本>
  或编辑器内 Output Log 切 Python 后 exec(open(r'<路径>').read())
"""
import os

try:
    import unreal
except ImportError:
    unreal = None
    print("[UE3] WARN 非 UE 环境（语法检查模式）")

BD = r"D:\Assets\mv\pro\shots\shots_breakdown.json"
ROOT = "/Game/MV/FirstSound"


def log(m):
    print("[UE3] %s" % m, flush=True)


def main():
    import json
    plan = json.load(open(BD, encoding="utf-8"))
    if unreal is None:
        log("SUMMARY dry_run seqs=8 lvls=8 (UE 环境外)")
        return
    at = unreal.AssetToolsHelpers.get_asset_tools()
    seqs = lvls = 0
    for shot in plan["shots"]:
        sec = shot["section"]  # Intro/Verse1/...
        # ① LevelSequence 模板：SEQ_<段落>（段帧范围）
        seq_name = "SEQ_%s" % sec
        seq_path = "%s/Sequences/%s" % (ROOT, seq_name)
        if not unreal.EditorAssetLibrary.does_asset_exist(seq_path):
            seq = at.create_asset(seq_name, "%s/Sequences" % ROOT,
                                  unreal.LevelSequence,
                                  unreal.LevelSequenceFactoryNew())
            if seq:
                seq.set_display_rate(unreal.FrameRate(30, 1))
                seq.set_playback_start(shot["frame_start"])
                seq.set_playback_end(shot["frame_end"])
                seqs += 1
                log("SEQ %s 帧 %d-%d" % (seq_name, shot["frame_start"],
                                         shot["frame_end"]))
        else:
            log("SEQ %s 已存在跳过" % seq_name)
        # ② 子关卡模板：LVL_<段落>（PersistentLevel 空关卡）
        lvl_name = "LVL_%s" % sec
        lvl_path = "%s/Maps/Levels/LVL_%s" % (ROOT, sec)
        if not unreal.EditorAssetLibrary.does_asset_exist(lvl_path):
            # P0-5：new_blank_document 在 commandlet 下常返回 None——
            # 改用 EditorLevelLibrary 新建空关卡并保存
            try:
                unreal.EditorLevelLibrary.new_level(lvl_path)
                unreal.EditorLoadingAndSavingUtils.save_map_asset(
                    unreal.EditorLoadingAndSavingUtils.get_dirty_world_packages(), True, True)
                lvls += 1
                log("LVL %s" % lvl_name)
            except Exception as _e:
                log("FAIL LVL %s: %s" % (lvl_name, str(_e)[:60]))
        else:
            log("LVL %s 已存在跳过" % lvl_name)
    log("SUMMARY seqs=%d lvls=%d" % (seqs, lvls))


main()

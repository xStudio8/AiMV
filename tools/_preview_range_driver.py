# -*- coding: utf-8 -*-
"""渲染预览范围切换 (编辑器会话 -ExecutePythonScript)。

把 MV_Master_Fritia 的播放范围临时设为副歌段帧范围并保存,
配合 render_mv.bat 全序列渲染实现"只出 10s 试片"。
环境变量 PREVIEW_RESTORE=1 时恢复原始范围 (2250-2550 -> 全长 0-6426)。

报告: Saved/MV/Log/<YYYYMMDD>/_preview_range_result.txt
"""
import os
import sys
import datetime

import unreal

SEQ_PATH = "/Game/MV/Sequences/彩虹节拍/MV_Master_Fritia.MV_Master_Fritia"
START, END = 2250, 2550
FULL_END = 6426
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import mv_log
LOG = mv_log.report_path("_preview_range_result.txt")
L = []


def report(msg):
    L.append(str(msg))
    unreal.log("[RANGE] %s" % msg)


def main():
    seq = unreal.EditorAssetLibrary.load_asset(SEQ_PATH.split(".")[0])
    if seq is None:
        report("MISSING %s" % SEQ_PATH)
        _write()
        unreal.SystemLibrary.quit_editor()
        return
    seqx = unreal.MovieSceneSequenceExtensions
    if os.environ.get("PREVIEW_RESTORE") == "1":
        seqx.set_playback_start(seq, 0)
        seqx.set_playback_end(seq, FULL_END)
        report("restored playback 0-%d" % FULL_END)
    else:
        seqx.set_playback_start(seq, START)
        seqx.set_playback_end(seq, END)
        report("set playback %d-%d (preview)" % (START, END))
    unreal.EditorAssetLibrary.save_asset(SEQ_PATH.split(".")[0],
                                         only_if_is_dirty=False)
    report("saved %s" % SEQ_PATH)
    _write()
    unreal.SystemLibrary.quit_editor()


def _write():
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        with open(LOG, "w", encoding="utf-8") as f:
            f.write("\n".join(L))
    except Exception as e:
        unreal.log("[RANGE] report err: %s" % e)


main()

# -*- coding: utf-8 -*-
"""补齐分批渲染边界丢失的帧（MRQ custom range end 不含导致）。
每次启动一个 UE 进程渲单帧，避免内存泄漏。

用法：python Scripts/MV/acom/patch_missing_frames.py 671 731
"""
import os
import sys
import glob
import subprocess
import time

# Scripts/MV（本文件在 acom/ 下一层）
_MV_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
_PROJECT_ROOT = os.path.dirname(_MV_ROOT)
if _MV_ROOT not in sys.path:
    sys.path.insert(0, _MV_ROOT)
try:
    from contract.paths import UE_CMD as _UE_CMD
except Exception:
    _UE_CMD = os.environ.get("MV_UE_CMD", "")
UE = _UE_CMD
PROJ = os.path.join(_PROJECT_ROOT, "VirtualStudio.uproject")
SEQ = "/Game/AnimationSample/Episodes/02_intro_beta/Intro_Beta_Edit"
MAP = "Intro_Beta_Master_lvl"
OUT = os.path.join(_PROJECT_ROOT, "Saved", "MV", "Render", "IntroBetaFull")
FRAMEDIR = os.path.join(OUT, "Intro_Beta_Edit")
AA = 4


def log(m):
    print("[%s] %s" % (time.strftime("%H:%M:%S"), m), flush=True)


def render_frame(f):
    # end 不含 -> 传 f+1 只渲第 f 帧
    cmd = [UE, PROJ, MAP, "-game",
           "-MoviePipelineLocalExecutorClass=/Script/MovieRenderPipelineCore.MoviePipelinePythonHostExecutor",
           "-ExecutorPythonClass=/Engine/PythonTypes.MvRenderExecutor",
           "-LevelSequence=" + SEQ, "-MVRes=720", "-MVOutDir=" + OUT,
           "-MVStartFrame=%d" % f, "-MVEndFrame=%d" % (f + 1),
           "-MVAASamples=%d" % AA,
           "-unattended", "-nopause", "-nosplash", "-log"]
    log("补帧 %d (UE range %d-%d)" % (f, f, f + 1))
    rc = subprocess.call(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    png = os.path.join(FRAMEDIR, "Intro_Beta_Edit.%04d.png" % f)
    ok = rc == 0 and os.path.exists(png)
    log("补帧 %d 结果: %s (rc=%d, png=%s)"
        % (f, "成功" if ok else "失败", rc, os.path.exists(png)))
    return ok


if __name__ == "__main__":
    frames = [int(x) for x in sys.argv[1:]]
    if not frames:
        print("用法: patch_missing_frames.py <帧号> [帧号...]")
        sys.exit(1)
    for f in frames:
        if not render_frame(f):
            log("补帧 %d 失败, 中止" % f)
            sys.exit(1)
    log("DONE 全部缺口帧补齐")

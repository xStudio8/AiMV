# -*- coding: utf-8 -*-
"""分批续渲 Intro_Beta 全片：每批独立 UE 进程，规避 MRQ 长时间内存泄漏。

从已有 PNG 的末帧+1 开始，每批 BATCH 帧，逐批调用 UE 命令行渲染。
每批结束 UE 退出 → 内存清零。全部渲完后再统一 mux 成 mp4。

用法（普通 python，不需要 UE 环境）：
    python Scripts/MV/acom/render_intro_batched.py
"""
import os
import glob
import subprocess
import time

# Scripts/MV（本文件在 acom/ 下一层）
_MV_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
_PROJECT_ROOT = os.path.dirname(_MV_ROOT)
try:
    import sys as _sys
    if _MV_ROOT not in _sys.path:
        _sys.path.insert(0, _MV_ROOT)
    from contract.paths import UE_CMD as _UE_CMD
except Exception:
    _UE_CMD = os.environ.get("MV_UE_CMD", "")
UE = _UE_CMD
PROJ = os.path.join(_PROJECT_ROOT, "VirtualStudio.uproject")
FFMPEG = os.path.join(_PROJECT_ROOT, "Plugins", "ue5-mmd-toolkit", "Tools", "ffmpeg", "ffmpeg.exe")
SEQ = "/Game/AnimationSample/Episodes/02_intro_beta/Intro_Beta_Edit"
MAP = "Intro_Beta_Master_lvl"
OUT = os.path.join(_PROJECT_ROOT, "Saved", "MV", "Render", "IntroBetaFull")
FRAMEDIR = os.path.join(OUT, "Intro_Beta_Edit")
SEQNAME = "Intro_Beta_Edit"

FPS = 24
AA = 4
BATCH = 60           # 每批帧数（内存安全档：实测240帧批内存爬到19GB+逼近崩溃，60帧稳定）
MAX_RETRY = 4        # 单批崩溃后重试次数（崩溃是随机的，重跑常能过）
TOTAL_END = 1927     # 末帧（0-based，共1928帧）
import sys as _sys, os as _os
_mv = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
if _mv not in _sys.path:
    _sys.path.insert(0, _mv)
import mv_log
LOG = mv_log.report_path("acom_batch_render.log")


def log(msg):
    line = "[%s] %s" % (time.strftime("%H:%M:%S"), msg)
    print(line, flush=True)
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def existing_max_frame():
    """返回已存在 PNG 的最大帧号；无则返回 -1。"""
    frames = []
    for p in glob.glob(os.path.join(FRAMEDIR, "%s.*.png" % SEQNAME)):
        base = os.path.basename(p)
        parts = base.split(".")
        if len(parts) >= 3 and parts[-2].isdigit():
            frames.append(int(parts[-2]))
    return max(frames) if frames else -1


def has_gaps():
    """检查现有帧是否有缺口。"""
    frames = sorted(int(os.path.basename(p).split(".")[-2])
                    for p in glob.glob(os.path.join(FRAMEDIR, "%s.*.png" % SEQNAME))
                    if os.path.basename(p).split(".")[-2].isdigit())
    if not frames:
        return False, None
    return (frames[-1] - frames[0] + 1) != len(frames), frames


def render_batch(start, end):
    # MRQ custom range 是 [start, end) —— end 不含。
    # 要渲到 end(含)，须传 end+1 给执行器，否则每批边界丢 1 帧。
    ue_end = end + 1
    cmd = [
        UE, PROJ, MAP, "-game",
        "-MoviePipelineLocalExecutorClass=/Script/MovieRenderPipelineCore.MoviePipelinePythonHostExecutor",
        "-ExecutorPythonClass=/Engine/PythonTypes.MvRenderExecutor",
        "-LevelSequence=" + SEQ,
        "-MVRes=720", "-MVOutDir=" + OUT,
        "-MVStartFrame=%d" % start, "-MVEndFrame=%d" % ue_end,
        "-MVAASamples=%d" % AA,
        "-unattended", "-nopause", "-nosplash", "-log",
    ]
    log("启动批次 帧 %d-%d (%d帧, UE end=%d)" % (start, end, end - start + 1, ue_end))
    t0 = time.time()
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    rc = proc.wait()
    dt = time.time() - t0
    log("批次 帧 %d-%d 结束 rc=%d 耗时%.1f分钟" % (start, end, rc, dt / 60))
    return rc


def mux_mp4():
    """全部帧齐后，从第一帧开始合成 mp4。"""
    frames = sorted(int(os.path.basename(p).split(".")[-2])
                    for p in glob.glob(os.path.join(FRAMEDIR, "%s.*.png" % SEQNAME))
                    if os.path.basename(p).split(".")[-2].isdigit())
    if not frames:
        log("无帧可合成")
        return False
    startnum = frames[0]
    mp4 = os.path.join(OUT, "%s.mp4" % SEQNAME)
    cmd = [FFMPEG, "-y", "-framerate", str(FPS), "-start_number", str(startnum),
           "-i", os.path.join(FRAMEDIR, "%s.%%04d.png" % SEQNAME),
           "-c:v", "libx264", "-crf", "17", "-pix_fmt", "yuv420p", mp4]
    log("合成 mp4: start=%d 共%d帧 -> %s" % (startnum, len(frames), mp4))
    rc = subprocess.call(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if rc == 0 and os.path.exists(mp4):
        log("mp4 完成: %.1fMB" % (os.path.getsize(mp4) / 1048576.0))
        return True
    log("mp4 合成失败 rc=%d" % rc)
    return False


def main():
    log("=" * 50)
    log("分批续渲开始 FPS=%d AA=%d BATCH=%d" % (FPS, AA, BATCH))
    gaps, frames = has_gaps()
    if gaps:
        log("错误：现有帧有缺口，需人工检查。首末=%s..%s" % (frames[0], frames[-1]))
        return
    start = existing_max_frame() + 1
    log("续渲起点帧=%d (已有末帧=%d), 目标末帧=%d" % (start, start - 1, TOTAL_END))

    while start <= TOTAL_END:
        end = min(start + BATCH - 1, TOTAL_END)
        rc = -1
        for attempt in range(1, MAX_RETRY + 1):
            rc = render_batch(start, end)
            if rc == 0:
                break
            mx = existing_max_frame()
            log("批次 帧%d-%d 第%d次失败 rc=%d, 现有末帧=%d. 3秒后重试"
                % (start, end, attempt, rc, mx))
            time.sleep(3)
        if rc != 0:
            log("批次 帧%d-%d 连续%d次失败, 中止续渲（已渲帧保留，可重跑本脚本续接）"
                % (start, end, MAX_RETRY))
            return
        # 每批后确认进度
        mx = existing_max_frame()
        log("进度确认：现有末帧=%d (%.1f%%)" % (mx, mx / float(TOTAL_END) * 100))
        start = end + 1

    log("全部帧渲染完成，开始合成 mp4")
    mux_mp4()
    log("=" * 50)
    log("DONE")


if __name__ == "__main__":
    main()

# -*- coding: utf-8 -*-
"""分批续渲 Intro_Beta 全片 v2（复用 FirstSound 管线的健壮逻辑）。

改动 vs v1：
  - 缺口自动补渲（v1 遇缺口直接 abort）
  - 启动前预检（UE进程/磁盘）
  - 始终从最早缺口开始，不会跳过断点
  - 更好的进度/失败日志

Intro_Beta: 24fps, 0-1927帧(共1928), 无音频(短片测试数据)

用法: python Scripts/MV/acom/render_intro_batched_v2.py
"""
import os
import glob
import subprocess
import time

# Scripts/MV（本文件在 acom/ 下一层）
_MV_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
_PROJECT_ROOT = os.path.dirname(_MV_ROOT)
import sys as _sys
if _MV_ROOT not in _sys.path:
    _sys.path.insert(0, _MV_ROOT)
try:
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
BATCH = int(os.environ.get("IB_BATCH", "60"))
MAX_RETRY = 4
TOTAL_START = int(os.environ.get("IB_START", "0"))
TOTAL_END = int(os.environ.get("IB_END", "1927"))
import sys as _sys, os as _os
_mv = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
if _mv not in _sys.path:
    _sys.path.insert(0, _mv)
import mv_log
LOG = mv_log.report_path("acom_batch_render_v2.log")


def log(msg):
    line = "[%s] %s" % (time.strftime("%H:%M:%S"), msg)
    print(line, flush=True)
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def frames_on_disk():
    frames = []
    for p in glob.glob(os.path.join(FRAMEDIR, "%s.*.png" % SEQNAME)):
        parts = os.path.basename(p).split(".")
        if len(parts) >= 3 and parts[-2].isdigit():
            f = int(parts[-2])
            if TOTAL_START <= f <= TOTAL_END:
                frames.append(f)
    return sorted(set(frames))


def missing_frames():
    have = set(frames_on_disk())
    return [f for f in range(TOTAL_START, TOTAL_END + 1) if f not in have]


def first_contiguous_run(missing):
    if not missing:
        return None, None
    s = missing[0]
    e = s
    for f in missing[1:]:
        if f == e + 1 and (e - s + 1) < BATCH:
            e = f
        else:
            break
    return s, e


def preflight():
    log("--- 预检 ---")
    try:
        out = subprocess.check_output(["tasklist", "/FI", "IMAGENAME eq UnrealEditor-Cmd.exe", "/NH"],
                                      stderr=subprocess.DEVNULL, timeout=10).decode("utf-8", "replace")
        count = out.count("UnrealEditor-Cmd.exe")
        log("UE进程: %d 个 %s" % (count, "警告" if count > 0 else "✓"))
    except Exception:
        pass
    try:
        import shutil
        free_gb = shutil.disk_usage(OUT).free / (1024**3)
        log("磁盘剩余 %.1fGB ✓" % free_gb)
    except Exception:
        pass
    log("--- 预检完成 ---")


def render_batch(start, end):
    ue_end = end + 1  # MRQ [start,end) —— end不含
    cmd = [UE, PROJ, MAP, "-game",
           "-MoviePipelineLocalExecutorClass=/Script/MovieRenderPipelineCore.MoviePipelinePythonHostExecutor",
           "-ExecutorPythonClass=/Engine/PythonTypes.MvRenderExecutor",
           "-LevelSequence=" + SEQ,
           "-MVRes=720", "-MVOutDir=" + OUT,
           "-MVStartFrame=%d" % start, "-MVEndFrame=%d" % ue_end,
           "-MVAASamples=%d" % AA,
           "-unattended", "-nopause", "-nosplash", "-log"]
    log("启动批次 帧 %d-%d (%d帧, UE end=%d)" % (start, end, end-start+1, ue_end))
    t0 = time.time()
    rc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).wait()
    log("批次 帧 %d-%d 结束 rc=%d 耗时%.1f分钟" % (start, end, rc, (time.time()-t0)/60))
    return rc


def mux_mp4():
    frames = frames_on_disk()
    if not frames:
        log("无帧可合成")
        return False
    s, e = frames[0], frames[-1]
    count = e - s + 1
    if len(frames) != count:
        log("错误：帧不连续，拒绝mux（%d帧，跨度%d）" % (len(frames), count))
        return False
    mp4 = os.path.join(OUT, "%s.mp4" % SEQNAME)
    cmd = [FFMPEG, "-y", "-framerate", str(FPS), "-start_number", str(s),
           "-i", os.path.join(FRAMEDIR, "%s.%%04d.png" % SEQNAME),
           "-c:v", "libx264", "-crf", "17", "-pix_fmt", "yuv420p", mp4]
    log("合成 mp4: 帧 %d-%d 共%d帧 %.1f秒" % (s, e, count, count/float(FPS)))
    rc = subprocess.call(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if rc == 0 and os.path.exists(mp4):
        log("mp4 完成: %.1fMB" % (os.path.getsize(mp4)/1048576.0))
        return True
    log("mp4 失败 rc=%d" % rc)
    return False


def main():
    log("=" * 56)
    log("IntroBeta 分批续渲 v2 FPS=%d BATCH=%d 范围=%d-%d" % (FPS, BATCH, TOTAL_START, TOTAL_END))
    preflight()
    total = TOTAL_END - TOTAL_START + 1
    log("目标 %d帧, 现有 %d帧" % (total, len(frames_on_disk())))

    while True:
        missing = missing_frames()
        if not missing:
            log("全部 %d 帧齐全" % total)
            break
        s, e = first_contiguous_run(missing)
        log("待渲 %d 帧, 下一批 %d-%d" % (len(missing), s, e))
        rc = -1
        for attempt in range(1, MAX_RETRY + 1):
            rc = render_batch(s, e)
            if rc == 0:
                break
            log("批次 %d-%d 第%d次失败, 3秒后重试" % (s, e, attempt))
            time.sleep(3)
        if rc != 0:
            log("批次 %d-%d 连续失败, 中止（重跑续接）" % (s, e))
            return
        after = len(frames_on_disk())
        log("进度: %d/%d (%.1f%%)" % (after, total, after/float(total)*100))

    mux_mp4()
    log("=" * 56)
    log("DONE")


if __name__ == "__main__":
    main()

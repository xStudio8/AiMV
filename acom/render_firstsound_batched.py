# -*- coding: utf-8 -*-
"""分批续渲 FirstSound MV 全片（FIRST_Master, 30fps, 5457帧）+ 音频 mux。

每批独立 UE 进程，规避 MRQ 长时间内存泄漏；崩溃自动重试；断点续渲；
缺口优先补齐；全部渲完后统一 mux 成带音乐 MP4。

用法（普通 python，不需要 UE 环境）：
    python Scripts/MV/acom/render_firstsound_batched.py

可选环境变量（用于测试/限定范围，避免污染正式输出）：
    FS_START / FS_END   渲染帧范围（含端点，默认 0-5456）
    FS_OUT              输出目录（默认 Saved/MV/Render/FirstSoundFull）
    FS_BATCH            每批帧数（默认 60）
    FS_AA               AA 采样（默认 4）
    FS_NO_AUDIO=1       跳过音频 mux（测试用）

注意：本脚本会跳过已存在的 PNG 帧（断点续渲）。
      如果中途调整过画面（相机/角色/灯光），必须先删除对应帧或整个 FRAMEDIR，
      否则会混入旧画面的帧。

v2 优化（2026-11-16）：
    - 加入音频 mux（MRQ 只出 PNG，最终 MP4 需手动配 最初的声音_audio.wav）
    - 重写缺口补渲：始终从最早缺口开始补，不会跳过断点
    - 启动前预检：UE进程/磁盘空间/音频文件
    - 短范围 mux 自动裁剪音频段（-ss / -t）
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
AUDIO = os.path.join(_PROJECT_ROOT, "Assets", "mv", "pro", "render", "bak", "最初的声音_audio.wav")  # 181.91s, 48kHz stereo
SEQ = "/Game/MV/FirstSound/Sequences/FIRST_Master"
MAP = "MV_Stage"
SEQNAME = "FIRST_Master"

FPS = 30
BATCH = int(os.environ.get("FS_BATCH", "60"))
MAX_RETRY = 4
TOTAL_START = int(os.environ.get("FS_START", "0"))
TOTAL_END = int(os.environ.get("FS_END", "5456"))  # 5457 帧, 0-based 末帧
AA = int(os.environ.get("FS_AA", "4"))
NO_AUDIO = os.environ.get("FS_NO_AUDIO", "") != ""
OUT = os.environ.get("FS_OUT", os.path.join(_PROJECT_ROOT, "Saved", "MV", "Render", "FirstSoundFull"))
FRAMEDIR = os.path.join(OUT, SEQNAME)
import sys as _sys, os as _os
_mv = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
if _mv not in _sys.path:
    _sys.path.insert(0, _mv)
import mv_log
LOG = mv_log.report_path("acom_firstsound_render.log")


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
            fnum = int(parts[-2])
            if TOTAL_START <= fnum <= TOTAL_END:
                frames.append(fnum)
    return sorted(set(frames))


def missing_frames():
    """返回范围内所有缺失帧列表。"""
    have = set(frames_on_disk())
    return [f for f in range(TOTAL_START, TOTAL_END + 1) if f not in have]


def preflight():
    """启动前检查：UE进程、磁盘空间、音频文件。"""
    log("--- 预检 ---")
    # 1) UE 进程
    try:
        out = subprocess.check_output(
            ["tasklist", "/FI", "IMAGENAME eq UnrealEditor-Cmd.exe", "/NH"],
            stderr=subprocess.DEVNULL, timeout=10).decode("utf-8", "replace")
        count = out.count("UnrealEditor-Cmd.exe")
        if count > 0:
            log("警告：检测到 %d 个 UnrealEditor-Cmd.exe 进程在运行（可能占用内存或写冲突）" % count)
        else:
            log("UE进程: 无 ✓")
    except Exception as e:
        log("UE进程检查跳过: %s" % e)

    # 2) 磁盘空间（D盘）
    try:
        import shutil
        free_gb = shutil.disk_usage(OUT).free / (1024 ** 3)
        need_gb = (TOTAL_END - TOTAL_START + 1) * 0.0015 * 2  # PNG约1-1.5MB/帧 + mp4
        log("磁盘剩余 %.1fGB, 预计需要 %.1fGB %s"
            % (free_gb, need_gb, "✓" if free_gb > need_gb else "✗ 空间不足!"))
        if free_gb < need_gb:
            log("错误：磁盘空间不足，中止")
            return False
    except Exception as e:
        log("磁盘检查跳过: %s" % e)

    # 3) 音频
    if not NO_AUDIO:
        if os.path.exists(AUDIO):
            log("音频文件: %s ✓" % os.path.basename(AUDIO))
        else:
            log("警告：音频文件不存在 %s — 将输出无声MP4" % AUDIO)
    log("--- 预检完成 ---")
    return True


def render_batch(start, end):
    # MRQ custom range 是 [start, end) —— end 不含，故传 end+1。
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


def first_contiguous_run(missing):
    """从缺失列表取最早一段连续帧（长度<=BATCH）。"""
    if not missing:
        return None, None
    start = missing[0]
    end = start
    for f in missing[1:]:
        if f == end + 1 and (end - start + 1) < BATCH:
            end = f
        else:
            break
    return start, end


def mux_mp4():
    frames = frames_on_disk()
    if not frames:
        log("无帧可合成")
        return False
    startnum, endnum = frames[0], frames[-1]
    count = endnum - startnum + 1
    mp4 = os.path.join(OUT, "%s.mp4" % SEQNAME)

    # 检查帧是否连续
    if len(frames) != count:
        log("错误：帧不连续（%d帧，跨度%d），拒绝mux。缺失: %s"
            % (len(frames), count, [f for f in range(startnum, endnum+1) if f not in frames][:20]))
        return False

    cmd = [FFMPEG, "-y", "-framerate", str(FPS), "-start_number", str(startnum),
           "-i", os.path.join(FRAMEDIR, "%s.%%04d.png" % SEQNAME)]

    # 音频：统一按视频帧段精确裁剪（-ss 输入定位 + -t 输出截断，不依赖 -shortest）。
    # wav 181.91s 与全片 5457帧/30fps=181.9s 天然对齐，裁剪到 count/FPS 即可。
    audio_input = False
    if not NO_AUDIO and os.path.exists(AUDIO):
        ss = startnum / float(FPS)
        dur = count / float(FPS)
        cmd += ["-ss", "%.4f" % ss, "-i", AUDIO,
                "-map", "0:v:0", "-map", "1:a:0",
                "-c:a", "aac", "-b:a", "192k", "-t", "%.4f" % dur]
        audio_input = True
        log("mux: 音频裁剪 ss=%.3fs dur=%.3fs" % (ss, dur))
    else:
        log("mux: 无声（NO_AUDIO或音频缺失）")

    cmd += ["-c:v", "libx264", "-crf", "17", "-pix_fmt", "yuv420p", mp4]
    log("合成 mp4: 帧 %d-%d 共%d帧 %.1f秒 %s -> %s"
        % (startnum, endnum, count, count/float(FPS), "含音频" if audio_input else "无声", mp4))
    rc = subprocess.call(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if rc == 0 and os.path.exists(mp4):
        size_mb = os.path.getsize(mp4) / 1048576.0
        log("mp4 完成: %.1fMB, %.1f 秒" % (size_mb, count / float(FPS)))
        return True
    log("mp4 合成失败 rc=%d" % rc)
    return False


def main():
    log("=" * 60)
    log("FirstSound 分批渲染 v2 FPS=%d AA=%d BATCH=%d 范围=%d-%d" % (FPS, AA, BATCH, TOTAL_START, TOTAL_END))
    log("OUT=%s" % OUT)
    if not preflight():
        return

    total_need = TOTAL_END - TOTAL_START + 1
    log("目标: %d帧 %.1f秒, 起始已有 %d帧" % (total_need, total_need/float(FPS), len(frames_on_disk())))

    while True:
        missing = missing_frames()
        if not missing:
            log("全部 %d 帧齐全" % total_need)
            break
        log("待渲 %d 帧, 最早缺口=%d, 末尾=%d" % (len(missing), missing[0], missing[-1]))
        s, e = first_contiguous_run(missing)
        log("下一批: 帧 %d-%d (%d帧)" % (s, e, e-s+1))

        rc = -1
        for attempt in range(1, MAX_RETRY + 1):
            rc = render_batch(s, e)
            if rc == 0:
                break
            log("批次 %d-%d 第%d次失败 rc=%d, 3秒后重试" % (s, e, attempt, rc))
            time.sleep(3)
        if rc != 0:
            log("批次 %d-%d 连续%d次失败，中止（已渲帧保留，重跑续接）" % (s, e, MAX_RETRY))
            return

        after = len(frames_on_disk())
        log("进度: %d/%d 帧 (%.1f%%)" % (after, total_need, after/float(total_need)*100))

    log("全部帧渲染完成，开始合成 mp4")
    mux_mp4()
    log("=" * 60)
    log("DONE")


if __name__ == "__main__":
    main()

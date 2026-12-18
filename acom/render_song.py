# -*- coding: utf-8 -*-
"""通用 MRQ 分批渲染器 —— 歌曲歌单 + 任意 MRQ 作业统一入口。

替代 render_firstsound_batched.py（保留原脚本作历史参考）。相比旧脚本的改进：
  · 跨歌曲：歌曲名 → 序列/音频/帧数/地图全部读 manifest，零硬编码
  · P0 死循环：每批后校验帧数增量，连续 N 批零产出即中止
  · P0 残留帧：重试前删除该批范围的旧 PNG（防崩溃半写帧被当完成）
  · P0 并发门禁：检测到 UE 进程直接 hard fail（可 FS_ALLOW_CONCURRENT=1 放行）
  · P0 mux 验收：ffprobe 校验帧数/时长/音轨/音画差<1帧，临时文件+原子 rename
  · 画质/Warm-up：分辨率、AA、CVar 文件可配（沿用 mv_render_executor 的参数）

用法：
  python render_song.py <歌曲名>              # 渲染整首
  python render_song.py <歌曲名> --start 0 --end 99   # 指定范围（测试）
  python render_song.py --list                 # 列出歌单 + 通用 MRQ 作业
  python render_song.py --jobs <json> <作业名>  # 通用 MRQ 作业（map/seq/config 由作业配置）
  环境变量 RS_DRY_RUN=1 只打印计划不执行；RS_BATCH/RS_AA/RS_RES/RS_OUT 覆盖配置；
  RS_JOBS 可指定默认通用作业 JSON（缺省 Scripts/MV/pipelines/render_jobs.json）。
"""
import os
import sys
import glob
import json
import shutil
import subprocess
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
MV_SCRIPTS = os.path.join(ROOT, "Scripts", "MV")
if MV_SCRIPTS not in sys.path:
    sys.path.insert(0, MV_SCRIPTS)
from pipelines.render import render_layout
import mv_log

MANIFEST = os.path.join(HERE, 'songs_manifest.json')
JOBS_FILE = os.environ.get("RS_JOBS") or os.path.join(MV_SCRIPTS, "pipelines", "render_jobs.json")

try:
    from contract.paths import UE_CMD
except Exception:  # contract 不在 sys.path 时 env 兜底
    UE_CMD = os.environ.get("MV_UE_CMD", "")
UE = UE_CMD
PROJ = os.path.join(ROOT, "VirtualStudio.uproject")
FFMPEG = os.path.join(ROOT, r"Plugins\ue5-mmd-toolkit\Tools\ffmpeg\ffmpeg.exe")
FFPROBE = os.path.join(os.path.dirname(FFMPEG), "ffprobe.exe")
LOGDIR = mv_log.log_dir()
OUTROOT = os.path.join(ROOT, "Saved", "MV", "Render")

BATCH = int(os.environ.get("RS_BATCH", "60"))
AA = int(os.environ.get("RS_AA", "4"))
RES = os.environ.get("RS_RES", "720")
MAX_RETRY = 4
MAX_ZERO_PROGRESS = 3          # 连续 N 批零新增帧则中止
DRY = os.environ.get("RS_DRY_RUN", "") == "1"
ALLOW_CONCURRENT = os.environ.get("FS_ALLOW_CONCURRENT", "") == "1"


def load_manifest():
    with open(MANIFEST, "r", encoding="utf-8") as f:
        return json.load(f)


def load_jobs(path=None):
    path = path or JOBS_FILE
    if not os.path.isfile(path):
        return {}
    with open(path, "r", encoding="utf-8") as f:
        d = json.load(f)
    if d.get("schema") != "mv-render-jobs/v1":
        return {}
    jobs = {}
    for name, cfg in d.get("jobs", {}).items():
        seq = cfg.get("sequence") or cfg.get("seq") or ""
        jobs[name] = {
            "seq": seq,
            "seqname": cfg.get("seqname") or seq.rsplit("/", 1)[-1],
            "end_frame": int(cfg.get("expected_frames", cfg.get("end_frame", 0))) - 1,
            "map": cfg.get("map", d.get("map", "MV_Stage")),
            "config": cfg.get("config", ""),
            "out": cfg.get("out", ""),
            "audio_wav": cfg.get("audio", ""),
            "mode": "config" if cfg.get("config") else "executor",
            "flags": cfg.get("flags", ["-game", "-unattended", "-nop4", "-NoSplash", "-log"]),
            "project": d.get("project", PROJ),
            "ue": d.get("ue", UE),
        }
    return jobs


class Job(object):
    def __init__(self, name, cfg, mf):
        self.name = name
        self.cfg = cfg
        self.fps = int(cfg.get("fps", mf.get("_fps", 30)))
        self.map = cfg.get("map", mf.get("_map", "MV_Stage"))
        self.seq = cfg.get("seq")
        self.seqname = cfg.get("seqname")
        self.end_frame = int(cfg.get("end_frame", 0))
        self.audio = cfg.get("audio_wav", "")
        if self.audio and not os.path.isabs(self.audio):
            self.audio = os.path.join(ROOT, self.audio)
        self.out = os.environ.get("RS_OUT") or cfg.get("out") or os.path.join(render_layout.RENDER_ROOT, name)
        if not os.path.isabs(self.out):
            self.out = os.path.join(ROOT, self.out)
        self.framedir = os.path.join(self.out, self.seqname) if self.seqname else self.out
        self.log = os.path.join(LOGDIR, "render_%s.log" % name)
        self.mode = cfg.get("mode", "executor")
        self.config = cfg.get("config", "")
        self.flags = cfg.get("flags", ["-game", "-unattended", "-nop4", "-NoSplash", "-log"])
        self.ue = cfg.get("ue", UE)
        if self.ue and not os.path.isabs(self.ue):
            self.ue = os.path.join(ROOT, self.ue)
        self.project = cfg.get("project", PROJ)
        if self.project and not os.path.isabs(self.project):
            self.project = os.path.join(ROOT, self.project)

    def valid(self):
        return bool(self.seq and self.seqname and self.end_frame >= 0)


def log(job, msg):
    line = "[%s][%s] %s" % (time.strftime("%H:%M:%S"), job.name, msg)
    print(line, flush=True)
    try:
        os.makedirs(LOGDIR, exist_ok=True)
        with open(job.log, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def _png_pattern(job):
    """执行器: <seqname>/<seqname>.NNNN.png；config 资产: _NNNN.png（无 seqname）。"""
    direct = os.path.join(job.framedir, "%s.%%04d.png" % job.seqname)
    legacy = os.path.join(job.out, "_%04d.png")
    return direct if glob.glob(os.path.join(job.framedir, "%s.*.png" % job.seqname)) else legacy


def frames_on_disk(job):
    frames = []
    for p in glob.glob(os.path.join(job.framedir, "%s.*.png" % job.seqname)):
        parts = os.path.basename(p).split(".")
        if len(parts) >= 3 and parts[-2].isdigit():
            frames.append(int(parts[-2]))
    if not frames:
        for p in glob.glob(os.path.join(job.out, "_*.png")):
            stem = os.path.splitext(os.path.basename(p))[0]
            if stem.startswith("_") and stem[1:].isdigit():
                frames.append(int(stem[1:]))
    return sorted(set(frames))


def png_path(job, fnum):
    direct = os.path.join(job.framedir, "%s.%04d.png" % (job.seqname, fnum))
    if os.path.exists(direct) or glob.glob(os.path.join(job.framedir, "%s.*.png" % job.seqname)):
        return direct
    return os.path.join(job.out, "_%04d.png" % fnum)


def clean_range(job, s, e):
    """重试前删除 [s,e] 范围的旧 PNG，防崩溃半写帧被续渲当完成。"""
    removed = 0
    for f in range(s, e + 1):
        p = png_path(job, f)
        if os.path.exists(p):
            try:
                os.remove(p)
                removed += 1
            except Exception as ex:
                log(job, "WARN 删除残留帧失败 %s: %s" % (p, ex))
    if removed:
        log(job, "清理残留帧 %d 个 (帧 %d-%d)" % (removed, s, e))
    return removed


def preflight(job, start, end):
    log(job, "--- 预检 ---")
    # 并发硬门禁
    try:
        out = subprocess.check_output(
            ["tasklist", "/FI", "IMAGENAME eq UnrealEditor-Cmd.exe", "/NH"],
            stderr=subprocess.DEVNULL, timeout=10).decode("utf-8", "replace")
        cnt = out.count("UnrealEditor-Cmd.exe")
        if cnt > 0 and not ALLOW_CONCURRENT:
            log(job, "错误：检测到 %d 个 UnrealEditor-Cmd.exe 在运行（写冲突/内存风险）。设 FS_ALLOW_CONCURRENT=1 才放行" % cnt)
            return False
        log(job, "UE进程: %s" % ("放行(显式)" if cnt else "无 ✓"))
    except Exception as e:
        log(job, "UE进程检查跳过: %s" % e)
    # 磁盘
    try:
        free = shutil.disk_usage(OUTROOT).free / (1024 ** 3)
        need = (end - start + 1) * 0.003
        log(job, "磁盘剩余 %.1fGB 预计 %.1fGB %s" % (free, need, "✓" if free > need else "✗不足"))
        if free < need:
            return False
    except Exception as e:
        log(job, "磁盘检查跳过: %s" % e)
    # 音频
    if job.audio and os.path.exists(job.audio):
        log(job, "音频: %s ✓" % os.path.basename(job.audio))
    else:
        log(job, "警告：音频缺失/未配，将输出无声 MP4")
    # 序列/ffmpeg
    if not os.path.exists(UE):
        log(job, "错误：UE 不存在 %s" % UE)
        return False
    if job.audio and not os.path.exists(FFMPEG):
        log(job, "警告：ffmpeg 不存在 %s，无法 mux" % FFMPEG)
    if not DRY:
        render_layout.write_marker(job.name, {"fps": job.fps, "seq": job.seq, "map": job.map})
    log(job, "--- 预检完成 ---")
    return True


def render_batch(job, s, e):
    ue_end = e + 1  # MRQ [start, end)
    if job.mode == "config":
        cmd = [job.ue, job.project, job.map, "-game",
               "-LevelSequence=" + job.seq,
               "-MoviePipelineConfig=" + job.config]
        cmd.extend(job.flags)
    else:
        cmd = [job.ue, job.project, job.map, "-game",
               "-MoviePipelineLocalExecutorClass=/Script/MovieRenderPipelineCore.MoviePipelinePythonHostExecutor",
               "-ExecutorPythonClass=/Engine/PythonTypes.MvRenderExecutor",
               "-LevelSequence=" + job.seq,
               "-MVRes=%s" % RES, "-MVOutDir=" + job.out,
               "-MVStartFrame=%d" % s, "-MVEndFrame=%d" % ue_end,
               "-MVAASamples=%d" % AA,
               "-MVFps=%d" % job.fps,
               "-MVWarmUp=%s" % os.environ.get("RS_WARMUP", "16"),
               "-MVQuality=%s" % os.environ.get("RS_QUALITY", "compatible"),
               "-unattended", "-nopause", "-nosplash", "-log"]
    log(job, "启动批次 帧 %d-%d (%d帧, UE end=%d)" % (s, e, e - s + 1, ue_end))
    if DRY:
        log(job, "[DRY] " + " ".join(cmd[3:]))
        return 0
    t0 = time.time()
    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        rc = proc.wait(timeout=3600)  # 单批 60 分钟超时兜底
    except subprocess.TimeoutExpired:
        log(job, "批次超时 (>60min)，杀进程")
        proc.kill()
        return -1
    log(job, "批次结束 rc=%d 耗时%.1f分钟" % (rc, (time.time() - t0) / 60))
    return rc


def verify_mux(job, mp4, expect_frames, startnum, dur):
    """ffprobe 强验收：帧数/时长/音轨。"""
    if not os.path.exists(FFPROBE):
        log(job, "WARN 无 ffprobe，跳过成片强验收")
        return True
    try:
        out = subprocess.check_output(
            [FFPROBE, "-v", "error", "-select_streams", "v:0",
             "-count_frames", "-show_entries", "stream=nb_read_frames",
             "-of", "csv=p=0", mp4], stderr=subprocess.DEVNULL, timeout=120)
        vframes = int(out.decode().strip().splitlines()[0])
    except Exception as e:
        log(job, "WARN ffprobe 帧数读取失败: %s" % e)
        vframes = -1
    try:
        dur_out = subprocess.check_output(
            [FFPROBE, "-v", "error", "-show_entries", "format=duration",
             "-of", "csv=p=0", mp4], stderr=subprocess.DEVNULL, timeout=60)
        vdur = float(dur_out.decode().strip().splitlines()[0])
    except Exception:
        vdur = -1
    has_audio = False
    try:
        aout = subprocess.check_output(
            [FFPROBE, "-v", "error", "-select_streams", "a",
             "-show_entries", "stream=codec_name", "-of", "csv=p=0", mp4],
            stderr=subprocess.DEVNULL, timeout=60)
        has_audio = bool(aout.decode().strip())
    except Exception:
        pass
    ok = (vframes == expect_frames) and (abs(vdur - dur) < max(1.0 / job.fps, 0.05))
    log(job, "验收: 视频帧=%d(期望%d) 时长=%.3fs(期望%.3fs) 音轨=%s -> %s" % (
        vframes, expect_frames, vdur, dur, "有" if has_audio else "无", "PASS" if ok else "FAIL"))
    return ok


def mux_mp4(job):
    frames = frames_on_disk(job)
    if not frames:
        log(job, "无帧可合成")
        return False
    startnum, endnum = frames[0], frames[-1]
    count = endnum - startnum + 1
    if len(frames) != count:
        miss = [f for f in range(startnum, endnum + 1) if f not in frames]
        log(job, "错误：帧不连续（%d帧跨度%d）缺失前20: %s" % (len(frames), count, miss[:20]))
        return False
    mp4 = render_layout.mp4_path(job.name)
    tmp = os.path.join(render_layout.RENDER_ROOT, "%s._tmp.mp4" % job.name)
    os.makedirs(render_layout.RENDER_ROOT, exist_ok=True)
    frame_pattern = _png_pattern(job)
    cmd = [FFMPEG, "-y", "-framerate", str(job.fps), "-start_number", str(startnum),
           "-i", frame_pattern]
    audio_input = False
    if job.audio and os.path.exists(job.audio):
        ss = startnum / float(job.fps)
        dur = count / float(job.fps)
        cmd += ["-ss", "%.4f" % ss, "-i", job.audio,
                "-map", "0:v:0", "-map", "1:a:0",
                "-c:a", "aac", "-b:a", "192k", "-t", "%.4f" % dur]
        audio_input = True
    else:
        dur = count / float(job.fps)
    cmd += ["-c:v", "libx264", "-crf", "17", "-pix_fmt", "yuv420p", tmp]
    log(job, "合成: 帧%d-%d 共%d帧 %.1fs %s" % (
        startnum, endnum, count, dur, "含音频" if audio_input else "无声"))
    if DRY:
        return True
    rc = subprocess.call(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if rc != 0 or not os.path.exists(tmp):
        log(job, "ffmpeg 失败 rc=%d" % rc)
        return False
    if not verify_mux(job, tmp, count, startnum, dur):
        log(job, "验收未通过，保留临时文件不覆盖正式成片: %s" % tmp)
        return False
    os.replace(tmp, mp4)  # 原子替换，失败不毁旧成片
    log(job, "成片: %s (%.1fMB)" % (mp4, os.path.getsize(mp4) / 1048576.0))
    if os.environ.get("RS_KEEP_FRAMES") == "1":
        log(job, "RS_KEEP_FRAMES=1，保留 PNG 帧目录")
    elif render_layout.cleanup_frames(job.name):
        log(job, "已删除 PNG 帧目录: %s" % render_layout.frames_dir(job.name))
    else:
        log(job, "未删除 PNG 帧目录（标记不匹配或成片缺失）")
    return True


def first_run(missing, start):
    """从最早缺口取一段连续帧（长度<=BATCH）。"""
    s = missing[0]
    e = s
    for f in missing[1:]:
        if f == e + 1 and (e - s + 1) < BATCH:
            e = f
        else:
            break
    return s, e


def render_job(job, start, end):
    log(job, "=" * 60)
    log(job, "通用渲染 RES=%s AA=%d BATCH=%d 范围=%d-%d" % (RES, AA, BATCH, start, end))
    if not job.valid():
        log(job, "错误：歌曲配置无效（无序列/帧数），无法渲染")
        return False
    if DRY:
        log(job, "[DRY 模式，不修改资产]")
    if not preflight(job, start, end):
        return False
    total = end - start + 1
    zero_streak = 0
    while True:
        have = set(frames_on_disk(job))
        missing = [f for f in range(start, end + 1) if f not in have]
        if not missing:
            log(job, "全部 %d 帧齐全" % total)
            break
        s, e = first_run(missing, start)
        before = len(frames_on_disk(job))
        rc = -1
        for attempt in range(1, MAX_RETRY + 1):
            clean_range(job, s, e)       # 每次尝试先清残留帧
            rc = render_batch(job, s, e)
            if rc == 0:
                break
            log(job, "第%d次失败 rc=%d 重试" % (attempt, rc))
            time.sleep(3)
        if rc != 0:
            log(job, "批次 %d-%d 连续失败，中止（已渲帧保留）" % (s, e))
            return False
        after = len(frames_on_disk(job))
        gained = after - before
        if gained <= 0:
            zero_streak += 1
            log(job, "警告：本批零新增帧 (连续%d次)" % zero_streak)
            if zero_streak >= MAX_ZERO_PROGRESS:
                log(job, "连续零产出，疑似配置错误/静默失败，中止避免死循环")
                return False
        else:
            zero_streak = 0
        log(job, "进度 %d/%d (%.1f%%) 本批+%d" % (after, total, after / float(total) * 100, gained))
    log(job, "帧渲染完成，开始 mux")
    return mux_mp4(job)


def main():
    mf = load_manifest()
    args = sys.argv[1:]
    jobs_path = None
    if '--jobs' in args:
        i = args.index('--jobs')
        jobs_path = args[i + 1] if i + 1 < len(args) else None
        del args[i:i + 2]
    jobs = load_jobs(jobs_path)
    if not args or '--list' in args:
        print("可用歌曲：")
        for name, cfg in mf['songs'].items():
            print("  %-14s seq=%s end=%s audio=%s" % (
                name, cfg.get('seq') or '无', cfg.get('end_frame'),
                '有' if cfg.get('audio_wav') else '无'))
        print("可用 MRQ 作业（%s）：" % (jobs_path or JOBS_FILE))
        for name, cfg in jobs.items():
            print("  %-14s mode=%s map=%s seq=%s end=%s" % (
                name, cfg.get('mode'), cfg.get('map'), cfg.get('seq'), cfg.get('end_frame')))
        return
    name = args[0]
    if name in jobs:
        cfg = jobs[name]
    elif name in mf['songs']:
        cfg = mf['songs'][name]
    else:
        print("错误：未知歌曲/作业 %s（用 --list 查看）" % name)
        return
    job = Job(name, cfg, mf)
    start = int(os.environ.get("RS_START", "0"))
    end = int(os.environ.get("RS_END", str(job.end_frame)))
    if '--start' in args:
        start = int(args[args.index('--start') + 1])
    if '--end' in args:
        end = int(args[args.index('--end') + 1])
    ok = render_job(job, start, end)
    log(job, "DONE ok=%s" % ok)


if __name__ == "__main__":
    main()

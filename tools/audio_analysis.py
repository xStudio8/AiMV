# -*- coding: utf-8 -*-
"""音频分析（纯标准库）：wav 时长 / BPM / 首拍 / 拍点网格。

模块功能：解析 16-bit PCM wav（下混为单声道），计算：
  - duration_sec        总时长
  - bpm                 onset 包络自相关估计（60–180 BPM 搜索域，含倍频校正）
  - first_downbeat_sec  首个强 onset（音乐第一拍）
  - beats               拍点网格（帧号，从 0 起、严格递增，符合
                        contract/sections.py 的 beats 契约：beats[0]=0、
                        frame_interval = fps*60/bpm）
依赖：仅标准库（wave + array，无 numpy）。16-bit PCM 之外的编码请先用
工程内置 ffmpeg（Plugins/ue5-mmd-toolkit/Tools/ffmpeg/）转码。

用法（Scripts/MV 下）:
  python tools/audio_analysis.py --audio <wav路径>                 # 只打印分析
  python tools/audio_analysis.py --song 霓裳羽衣 --write          # 分析并写回 examples/<歌>.json
选项:
  --fps 30          拍点网格帧率（默认 30，与工程契约一致）
  --bpm-min/--bpm-max  搜索域（默认 60/180）
报告: <项目>/Saved/MV/Log/<YYYYMMDD>/AudioAnalysis_result.txt（mv_log 统一出口）。
"""
import argparse
import json
import os
import sys
import wave
from array import array

HERE = os.path.dirname(os.path.abspath(__file__))
MV = os.path.dirname(HERE)
if MV not in sys.path:
    sys.path.insert(0, MV)

import mv_log

#: onset 包络的跳步（样本数）——44.1kHz 下约 86.1 Hz 包络率
HOP = 512
#: BPM 搜索域
BPM_MIN, BPM_MAX = 60.0, 180.0


def read_wav_mono(path):
    """读取 16-bit PCM wav，取左声道（C 级切片，供批量模式提速），返回 (rate, samples)。"""
    with wave.open(path, "rb") as w:
        if w.getsampwidth() != 2:
            raise ValueError("仅支持 16-bit PCM wav（got sampwidth=%d）: %s" % (w.getsampwidth(), path))
        rate = w.getframerate()
        channels = w.getnchannels()
        data = array("h")
        data.frombytes(w.readframes(w.getnframes()))
    mono = (data[0::channels] if channels > 1 else data).tolist()
    return rate, mono


def onset_envelope(samples, hop=HOP):
    """每 hop 一个 RMS 值的能量包络（去直流）。"""
    env = []
    pos = 0
    n = len(samples)
    while pos < n:
        end = min(pos + hop, n)
        seg = samples[pos:end]
        s = 0.0
        for v in seg:
            s += v * v
        env.append((s / max(len(seg), 1)) ** 0.5)
        pos += hop
    return env


def estimate_bpm(env, env_rate, bpm_min=BPM_MIN, bpm_max=BPM_MAX):
    """onset 包络自相关选周期，返回 (bpm, score)。含倍频校正（优先慢速假设）。"""
    # onset 强度（半波差分）
    onset = [max(0.0, env[i] - env[i - 1]) for i in range(1, len(env))]
    mean = sum(onset) / len(onset) if onset else 0.0
    onset = [v - mean for v in onset]
    lag_min = int(env_rate * 60.0 / bpm_max)
    lag_max = int(env_rate * 60.0 / bpm_min)
    best = (0.0, 0)
    second = 0.0
    for lag in range(max(lag_min, 2), min(lag_max + 1, len(onset) - 1)):
        score = 0.0
        for i in range(0, len(onset) - lag, lag):
            score += onset[i] * onset[i + lag]
        # 倍频校正：长周期（慢 BPM）同样得分时优先
        score *= 1.0 + (lag / (env_rate * 60.0 / bpm_min)) * 0.05
        if score > best[0]:
            if best[1] and abs(best[1] - lag) >= 2:
                second = best[0]
            best = (score, lag)
        elif score > second and abs(best[1] - lag) >= 2:
            second = score
    lag = best[1] if best[1] else int(env_rate * 60.0 / 120.0)
    # 置信度 = 最优峰/次优峰（lag 差 >= 2），无次优峰视为唯一峰（1.0）
    confidence = 1.0 if second <= 0 else min(1.0, best[0] / second)
    return 60.0 * env_rate / lag, best[0], confidence


def first_downbeat_sec(onset_times, onset_strengths, duration):
    """首个显著 onset（>= 2×中位强度）作为音乐第一拍。"""
    strong = sorted(onset_strengths)
    med = strong[len(strong) // 2] if strong else 0.0
    threshold = max(med * 2.0, 1e-9)
    for t, s in zip(onset_times, onset_strengths):
        if s >= threshold and t <= min(10.0, duration):
            return t
    return 0.0


def analyze(path, fps=30, bpm_min=BPM_MIN, bpm_max=BPM_MAX):
    """完整分析：返回 dict(duration_sec, bpm, first_downbeat_sec, beats, frame_interval)。"""
    rate, samples = read_wav_mono(path)
    duration = len(samples) / rate
    env_rate = rate / HOP
    env = onset_envelope(samples)
    bpm, _score, bpm_conf = estimate_bpm(env, env_rate, bpm_min, bpm_max)
    # onset 时刻与强度（用于首拍）
    onset = [max(0.0, env[i] - env[i - 1]) for i in range(1, len(env))]
    threshold = sum(onset) / len(onset) * 1.5 if onset else 0.0
    onset_times = [i / env_rate for i, v in enumerate(onset) if v > threshold]
    onset_strengths = [v for v in onset if v > threshold]
    first = first_downbeat_sec(onset_times, onset_strengths, duration)
    beat_sec = 60.0 / bpm
    # 拍点网格：从 0 起（契约要求 beats[0]=0），覆盖到时长尽头
    frames = []
    t = 0.0
    while t < duration:
        frames.append(int(round(t * fps)))
        t += beat_sec
    return {
        "duration_sec": round(duration, 3),
        "bpm": round(bpm, 2),
        "bpm_confidence": round(bpm_conf, 3),
        "first_downbeat_sec": round(first, 3),
        "beats": frames,
        "frame_interval": round(60.0 * fps / bpm, 4) if bpm else 0.0,
    }


def verify_result(r, bpm_min=BPM_MIN, bpm_max=BPM_MAX):
    """逐首验证分析结果的合理性。返回 (level, problems)：level = OK/WARN/FAIL。"""
    problems = []
    level = "OK"
    if r["duration_sec"] <= 0:
        problems.append("时长<=0")
    if not (bpm_min <= r["bpm"] <= bpm_max):
        problems.append("bpm=%.2f 超出搜索域" % r["bpm"])
    beats = r["beats"]
    if not beats or beats[0] != 0:
        problems.append("beats[0]!=0")
    if any(b <= a for a, b in zip(beats, beats[1:])):
        problems.append("beats 非严格递增")
    # 拍点覆盖：末拍应接近时长（±2 拍内），fps=30 契约
    if r["bpm"] and beats:
        last_sec = beats[-1] / 30.0
        if abs(last_sec - r["duration_sec"]) > 2.0 * 60.0 / r["bpm"]:
            problems.append("拍点覆盖不足: 末拍=%.1fs 时长=%.1fs" % (last_sec, r["duration_sec"]))
    if len(problems) >= 2 or "时长<=0" in problems or "beats 非严格递增" in problems:
        level = "FAIL"
    elif problems:
        level = "WARN"
    return level, problems


def find_ffmpeg():
    """定位 ffmpeg：工程内置优先，其次 PATH。"""
    cand = os.path.join(os.path.dirname(os.path.dirname(MV)), "Plugins",
                        "ue5-mmd-toolkit", "Tools", "ffmpeg", "ffmpeg.exe")
    if os.path.isfile(cand):
        return cand
    return "ffmpeg"


def transcode_to_wav(src, tmp_dir, ffmpeg):
    """mp3/m4a 等 → 44.1kHz/2ch/16bit wav（Saved/MV/Log/<日期>/）。

    用 subprocess 列表参数不经 shell，规避 cmd 对中文/特殊字符文件名的引号问题。
    """
    os.makedirs(tmp_dir, exist_ok=True)
    base = os.path.splitext(os.path.basename(src))[0]
    dst = os.path.join(tmp_dir, base + "_aaw.wav")
    if os.path.isfile(dst) and os.path.getmtime(dst) >= os.path.getmtime(src):
        return dst
    import subprocess
    rc = subprocess.run(
        [ffmpeg, "-v", "error", "-i", src, "-ar", "44100", "-ac", "2",
         "-sample_fmt", "s16", dst, "-y"],
        capture_output=True, text=True, errors="replace")
    if rc.returncode != 0 or not os.path.isfile(dst):
        sys.stderr.write("[transcode] %s: %s" % (src, (rc.stderr or "")[-200:]))
        return None
    return dst


AUDIO_EXTS = (".wav", ".mp3", ".m4a", ".flac", ".ogg")


def run_batch(root, fps, bpm_min, bpm_max, ffmpeg=None):
    """批量分析 root 下全部音频文件，返回 (results, report_lines)。"""
    ffmpeg = ffmpeg or find_ffmpeg()
    tmp_dir = mv_log.log_dir(create=True)
    files = []
    for root_dir, _dirs, names in os.walk(root):
        for n in sorted(names):
            if n.lower().endswith(AUDIO_EXTS):
                files.append(os.path.join(root_dir, n))
    lines = ["批量音频分析  root=%s  文件数=%d" % (root, len(files)), "=" * 70]
    results = []
    n_ok = n_warn = n_fail = 0
    for i, path in enumerate(files, 1):
        rel = os.path.relpath(path, root)
        try:
            src = path
            if not path.lower().endswith(".wav"):
                src = transcode_to_wav(path, tmp_dir, ffmpeg)
                if not src:
                    lines.append("[FAIL] %-60s 转码失败" % rel)
                    results.append({"file": rel, "level": "FAIL", "problems": ["转码失败"]})
                    n_fail += 1
                    continue
            r = analyze(src, fps, bpm_min, bpm_max)
            r["file"] = rel
            level, problems = verify_result(r, bpm_min, bpm_max)
            r["level"] = level
            r["problems"] = problems
            if level == "FAIL":
                n_fail += 1
            elif level == "WARN":
                n_warn += 1
            else:
                n_ok += 1
            lines.append("[%s] %-58s %.1fs bpm=%.1f 首拍=%.2fs beats=%d %s" % (
                level, rel, r["duration_sec"], r["bpm"], r["first_downbeat_sec"],
                len(r["beats"]), "; ".join(problems)))
            results.append(r)
        except Exception as e:
            lines.append("[FAIL] %-60s 异常: %s" % (rel, e))
            results.append({"file": rel, "level": "FAIL", "problems": [str(e)]})
            n_fail += 1
        if i % 25 == 0:
            lines.append("-- 进度 %d/%d (OK=%d WARN=%d FAIL=%d)" % (i, len(files), n_ok, n_warn, n_fail))
    lines.append("=" * 70)
    lines.append("TOTAL=%d OK=%d WARN=%d FAIL=%d" % (len(files), n_ok, n_warn, n_fail))
    return results, lines


def main():
    ap = argparse.ArgumentParser(description="音频分析：时长/BPM/首拍/拍点网格")
    ap.add_argument("--audio", help="wav 路径（与 --song 连用时覆盖 outfit_map 的 audio_src，适用于 mp3 转码或 audio_src 缺失）")
    ap.add_argument("--batch", help="批量模式：递归分析该目录下全部音频文件")
    ap.add_argument("--song", help="examples/<歌>.json 歌名（与 --write 连用写回）")
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--bpm-min", type=float, default=BPM_MIN)
    ap.add_argument("--bpm-max", type=float, default=BPM_MAX)
    ap.add_argument("--write", action="store_true", help="把结果写回 examples/<歌>.json")
    args = ap.parse_args()

    if args.batch:
        results, lines = run_batch(args.batch, args.fps, args.bpm_min, args.bpm_max)
        out = mv_log.report_path("AudioAnalysis_batch.txt")
        with open(out, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        json_out = out.replace(".txt", ".json")
        with open(json_out, "w", encoding="utf-8") as f:
            json.dump(results, f, ensure_ascii=False, indent=1)
        print("\n".join(lines))
        print("REPORT=%s\nJSON=%s" % (out, json_out))
        return 1 if any(r["level"] == "FAIL" for r in results) else 0
    L = []
    if args.song:
        examples = os.path.join(MV, "workflow", "s01_preprod", "examples", args.song + ".json")
        spec = json.load(open(examples, encoding="utf-8"))
        outfits = json.load(open(os.path.join(MV, "contract", "outfit_map.json"), encoding="utf-8"))
        audio_src = (outfits.get("songs", outfits).get(args.song) or {}).get("audio_src")
        if args.audio:
            audio_src = args.audio
        if not audio_src or not os.path.isfile(audio_src):
            print("[ERR] 音频源不存在: %s" % audio_src, file=sys.stderr)
            return 1
        result = analyze(audio_src, args.fps, args.bpm_min, args.bpm_max)
        L.append("[%s] duration=%.3fs bpm=%.2f first_downbeat=%.3fs beats=%d" % (
            args.song, result["duration_sec"], result["bpm"],
            result["first_downbeat_sec"], len(result["beats"])))
        if args.write:
            spec["bpm"] = result["bpm"]
            spec["audio"] = audio_src
            spec["beats"] = {"bpm": result["bpm"],
                             "first_downbeat_sec": result["first_downbeat_sec"],
                             "beats": result["beats"],
                             "frame_interval": result["frame_interval"]}
            with open(examples, "w", encoding="utf-8") as f:
                json.dump(spec, f, ensure_ascii=False, indent=2)
            L.append("[%s] 写回 %s (bpm=%.2f beats=%d)" % (
                args.song, examples, result["bpm"], len(result["beats"])))
    elif args.audio:
        result = analyze(args.audio, args.fps, args.bpm_min, args.bpm_max)
        L.append("[audio] %s" % json.dumps(result, ensure_ascii=False))
    else:
        ap.print_help()
        return 1
    out = mv_log.report_path("AudioAnalysis_result.txt")
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    print("\n".join(L))
    print("REPORT=%s" % out)
    return 0


if __name__ == "__main__":
    sys.exit(main())

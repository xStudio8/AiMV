# -*- coding: utf-8 -*-
"""《最初的声音》音频实测分析：能量曲线 / 段落边界 / BPM / 节拍网格。
纯 Python + ffmpeg，无第三方库依赖。

原理：
1. ffmpeg 把 wav 降采样到 100Hz mono s16le，输出原始 PCM 到 stdout
2. 按 0.5 秒窗口算 RMS 能量 → 找段落边界（能量突变点）
3. 对 onset（能量一阶差分）做自相关 → 估 BPM
4. 输出每 0.5 秒能量表 + 结构建议
"""
import subprocess
import struct
import math
import os
import sys

# Scripts/MV（本文件在 acom/ 下一层）
_MV_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
_PROJECT_ROOT = os.path.dirname(_MV_ROOT)

FFMPEG = os.path.join(_PROJECT_ROOT, "Plugins", "ue5-mmd-toolkit", "Tools", "ffmpeg", "ffmpeg.exe")
WAV = os.path.join(_PROJECT_ROOT, "Assets", "mv", "pro", "render", "bak", "最初的声音_audio.wav")
FPS = 30
SR = 100  # 降采样到 100Hz
HOP = 0.5  # 0.5秒窗口
TOTAL_SEC = 181.91
TOTAL_FRAMES = 5457


def read_pcm():
    cmd = [FFMPEG, "-hide_banner", "-loglevel", "error", "-i", WAV,
           "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"]
    raw = subprocess.check_output(cmd)
    n = len(raw) // 2
    samples = struct.unpack("<%dh" % n, raw[:n*2])
    return [s / 32768.0 for s in samples]


def energy_curve(samples):
    win = int(SR * HOP)
    e = []
    for i in range(0, len(samples) - win + 1, win):
        chunk = samples[i:i+win]
        rms = math.sqrt(sum(x*x for x in chunk) / win)
        e.append(rms)
    return e


def main():
    print("=== 读取音频 PCM (降采样 %dHz) ===" % SR)
    samples = read_pcm()
    print("采样数=%d 时长=%.2fs" % (len(samples), len(samples)/float(SR)))

    e = energy_curve(samples)
    print("能量窗口数=%d (%.1fs/窗)" % (len(e), HOP))
    peak = max(e)
    print("峰值RMS=%.4f" % peak)

    # 归一化到 0-10 能量刻度
    norm = [min(10.0, x / peak * 10.0) for x in e]

    print("\n=== 每 2 秒能量曲线 (0-10) ===")
    line = ""
    for i in range(0, len(norm), 4):  # 每4窗=2秒
        t = i * HOP
        v = sum(norm[i:i+4]) / min(4, len(norm)-i)
        bar = "#" * int(v)
        line += "%5.0fs %4.1f %s\n" % (t, v, bar)
    print(line)

    # 段落边界：用滑动窗口能量均值的变化率找突变
    print("=== 段落边界候选（2秒均值能量变化 > 25%）===")
    winsize = 4  # 2秒
    means = [sum(norm[i:i+winsize])/winsize for i in range(0, len(norm)-winsize+1, winsize)]
    boundaries = []
    for i in range(1, len(means)):
        prev, cur = means[i-1], means[i]
        if prev < 0.15:
            continue
        change = abs(cur - prev) / prev
        if change > 0.25:
            t = i * winsize * HOP
            boundaries.append((t, prev, cur, change))
            print("  t=%6.1fs frame=%5d  %.2f -> %.2f  Δ=%.0f%%"
                  % (t, int(t*FPS), prev, cur, change*100))

    # BPM 自相关：对 onset 强度序列做自相关
    print("\n=== BPM 估计（onset 自相关）===")
    # onset = 能量正差分
    onset = [max(0.0, norm[i] - norm[i-1]) for i in range(1, len(norm))]
    # 自相关 lag 1-40 (对应 0.5s-20s)
    scores = []
    for lag in range(2, 41):
        s = 0.0
        for i in range(len(onset)-lag):
            s += onset[i] * onset[i+lag]
        scores.append((lag, s))
    scores.sort(key=lambda x: -x[1])
    print("Top lag (×0.5s):", [(l, round(s,2)) for l,s in scores[:8]])
    # lag*0.5s 是一拍或几拍，BPM = 60/(lag*0.5) = 120/lag
    candidates = []
    for lag, s in scores[:8]:
        bpm = 120.0 / lag
        # 换算到 60-180 常规范围
        while bpm < 60: bpm *= 2
        while bpm > 180: bpm /= 2
        candidates.append((round(bpm,1), lag))
    print("BPM 候选:", candidates)

    # 每 8 拍网格（假设从能量突变点起拍）——输出给结构表参考
    print("\n=== 当前 8 机位切镜点（比例均分，用于对照）===")
    shot_bounds = [(0.00,0.12),(0.12,0.25),(0.25,0.38),(0.38,0.50),
                   (0.50,0.62),(0.62,0.75),(0.75,0.88),(0.88,1.00)]
    for i,(a,b) in enumerate(shot_bounds):
        f0 = int(a*TOTAL_FRAMES)
        f1 = int(b*TOTAL_FRAMES)
        print("  机位%d: 帧%5d-%5d  %6.2fs-%6.2fs" % (i+1,f0,f1,f0/FPS,f1/FPS))


if __name__ == "__main__":
    main()

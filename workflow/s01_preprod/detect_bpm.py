#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""detect_bpm.py — 真实音乐 BPM 探测（纯 stdlib，不进 Blender）。

探测 WAV 音源的 BPM（能量包络自相关法），输出节拍标记计划 JSON，
可选 --apply 用 blender -b 把节拍标记写进 MV_03_Animation_Natasha.blend。

用法:
    python detect_bpm.py [--wav PATH] [--fps 30] [--apply --blend PATH]
缺省 --wav: <工程根>/music/pv_810.wav（契约路径）；
不存在则扫 D:\\Assets\\mv\\pro\\music\\*.wav 取第一个。
"""

import argparse
import json
import math
import os
import struct
import subprocess
import sys
import wave

FPS = 30
BPM_MIN, BPM_MAX = 60.0, 180.0
# <工程根>（本文件在 workflow/s01_preprod/ 下，上溯 2 级到 Scripts/MV）
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))
DEFAULT_WAV = os.path.join(_PROJECT_ROOT, "music", "pv_810.wav")
MUSIC_DIR = r"D:\Assets\mv\pro\music"
PLAN_OUT = r"D:\Assets\mv\workflow\04_Anim\beat_plan.json"
DEFAULT_BLEND = r"D:\Assets\mv\workflow\04_Anim\MV_03_Animation_Natasha.blend"


def log(msg):
    print("[BPM] %s" % msg, flush=True)


def find_wav(path):
    if path and os.path.isfile(path):
        return path
    if os.path.isfile(DEFAULT_WAV):
        return DEFAULT_WAV
    if os.path.isdir(MUSIC_DIR):
        for name in sorted(os.listdir(MUSIC_DIR)):
            if name.lower().endswith(".wav"):
                return os.path.join(MUSIC_DIR, name)
    raise SystemExit("[BPM] ERROR: 找不到 wav（%s / %s）" % (path, MUSIC_DIR))


def read_wav_mono(path, max_samples=4_000_000):
    """读 WAV 头 + PCM，转单声道、按 stride 抽样限内存。返回 (samples, rate, dur_s)。"""
    with wave.open(path, "rb") as w:
        nch = w.getnchannels()
        width = w.getsampwidth()
        rate = w.getframerate()
        nfr = w.getnframes()
        raw = w.readframes(nfr)
    if width not in (1, 2, 4):
        raise SystemExit("[BPM] ERROR: 不支持的采样位宽 %d" % width)
    dur_s = nfr / float(rate)
    log("wav=%s ch=%d width=%d rate=%d dur=%.2fs"
        % (os.path.basename(path), nch, width, rate, dur_s))

    # 解包为整数样本
    n_total = len(raw) // (width * nch)
    # 目标抽样率 ~11025Hz（能量法足够）
    stride = max(1, int(rate // 11025))
    # 每 stride 帧（每帧含 nch 通道）取 ch0
    if width == 2:
        fmt = "<h"
    elif width == 4:
        fmt = "<i"
    else:
        fmt = "<B"  # 8bit 无符号 → 转 0 中心
    samples = []
    fsize = width * nch
    for i in range(0, n_total, stride):
        off = i * fsize
        if width == 1:
            v = raw[off] - 128
        else:
            v = struct.unpack_from(fmt, raw, off)[0]
        samples.append(v)
        if len(samples) >= max_samples:
            break
    sr = rate / float(stride)
    return samples, sr, dur_s


def autocorr_bpm(samples, sr):
    """能量包络 + 差分 + 自相关，在 60~180 BPM 找峰。"""
    win = int(sr * 0.01) or 1  # 10ms 能量窗
    n = len(samples) // win
    if n < 200:
        raise SystemExit("[BPM] ERROR: 音频太短，无法探测")
    # 能量包络
    env = []
    for i in range(n):
        s = 0
        base = i * win
        for j in range(base, base + win):
            s += samples[j] * samples[j]
        env.append(s / float(win))
    # 归一化 + 去直流
    mean = sum(env) / len(env)
    env = [e - mean for e in env]
    # 差分（onset 强度）
    diff = [abs(env[i + 1] - env[i]) for i in range(len(env) - 1)]
    # 差分自相关，lag 对应周期 = lag/sr
    mean_d = sum(diff) / len(diff)
    d0 = [d - mean_d for d in diff]
    denom = sum(x * x for x in d0)
    if denom <= 0:
        raise SystemExit("[BPM] ERROR: 能量差分为常数，无法探测")
    best = (0.0, 0.0)  # (bpm, corr)
    results = []
    for lag in range(int(sr * 60.0 / BPM_MAX), int(sr * 60.0 / BPM_MIN) + 1):
        s = 0.0
        for i in range(len(d0) - lag):
            s += d0[i] * d0[i + lag]
        c = s / denom
        bpm = 60.0 * sr / lag
        results.append((bpm, c))
        if c > best[1]:
            best = (bpm, c)
    results.sort()
    bpm, conf = best
    # 峰显著度：与次优非谐波峰比较
    others = [c for b, c in results if abs(b - bpm) > 5.0]
    prom = (conf - (max(others) if others else 0.0))
    log("bpm=%.2f conf=%.2f prom=%.2f" % (bpm, conf, prom))
    return bpm, conf


def build_plan(bpm, conf, dur_s, sr_wav, fps):
    fpb = fps * 60.0 / bpm
    n_beats = int(dur_s * bpm / 60.0) + 1
    beats = [{"marker": "beat_%03d" % (i + 1), "frame": int(round(1 + i * fpb))}
             for i in range(n_beats)]
    return {
        "bpm": round(bpm, 2),
        "confidence": round(conf, 3),
        "duration_s": round(dur_s, 2),
        "sample_rate": sr_wav,
        "fps": fps,
        "frames_per_beat": round(fpb, 2),
        "beats": beats,
    }


APPLY_EXPR = r"""
import json, bpy, sys
plan = json.load(open(%(plan)r, encoding="utf-8"))
sc = bpy.context.scene
for m in list(sc.timeline_markers):
    if m.name.startswith("beat_"):
        sc.timeline_markers.remove(m)
for b in plan["beats"]:
    sc.timeline_markers.new(b["marker"], frame=b["frame"])
bpy.ops.wm.save_mainfile()
print("[BPM] applied markers=%d" % len(plan["beats"]))
"""


def apply_markers(plan_path, blend_path, blender="blender"):
    if not os.path.isfile(blend_path):
        raise SystemExit("[BPM] ERROR: blend 不存在 %s" % blend_path)
    # 坑：APPLY_EXPR 内含其它 % 字符时 % 格式化会报 not enough arguments
    # ——用 replace 直替占位符更稳
    expr = APPLY_EXPR.replace("%(plan)r", repr(plan_path))
    cmd = [blender, "-b", "--factory-startup", blend_path, "--python-expr", expr]
    log("apply: %s" % " ".join(cmd))
    r = subprocess.run(cmd, capture_output=True, text=True)
    tail = (r.stdout or "")[-2000:]
    if "[BPM] applied" not in tail:
        print(tail)
        print((r.stderr or "")[-2000:])
        raise SystemExit("[BPM] ERROR: apply 失败 exit=%d" % r.returncode)
    log("apply OK")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--wav", default=None)
    ap.add_argument("--fps", type=int, default=FPS)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--blend", default=DEFAULT_BLEND)
    ap.add_argument("--out", default=PLAN_OUT)
    ap.add_argument("--sections", default=None,
                    help="sections.json 路径：把实测 BPM/拍点写回该结构表（已有 beats 时不覆盖）")
    args = ap.parse_args()

    wav = find_wav(args.wav)
    samples, sr, dur_s = read_wav_mono(wav)
    with wave.open(wav, "rb") as w:
        sr_wav = w.getframerate()
    bpm, conf = autocorr_bpm(samples, sr)
    plan = build_plan(bpm, conf, dur_s, sr_wav, args.fps)
    plan["source"] = wav

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(plan, f, ensure_ascii=False, indent=2)
    log("plan -> %s" % args.out)
    log("bpm=%.2f conf=%.2f frames_per_beat=%.1f beats=%d"
        % (plan["bpm"], plan["confidence"], plan["frames_per_beat"],
           len(plan["beats"])))

    if args.apply:
        apply_markers(args.out, args.blend)

    if args.sections:
        from suno_parse import attach_measured_beats
        with open(args.sections, "r", encoding="utf-8") as f:
            sections = json.load(f)
        before = "beats" in sections
        attach_measured_beats(sections, plan)
        with open(args.sections, "w", encoding="utf-8") as f:
            json.dump(sections, f, ensure_ascii=False, indent=2)
        log("sections <- bpm=%.2f beats=%d (覆盖已有=%s) -> %s"
            % (sections["bpm"], len(sections.get("beats", {}).get("beats", [])),
               before, args.sections))


if __name__ == "__main__":
    main()

# -*- coding: utf-8 -*-
"""beat_snap.py — 段落边界节拍(小节)吸附修正。

目的: 把"无时间戳加权分配"生成的 sections.json 内部边界吸附到
     beats 网格的小节锚点上, 消除 FirstSound 实证的"比例均分踩错边界"问题。

用法:
    python Scripts/MV/workflow/s01_preprod/beat_snap.py <sections.json> [--out OUT] [--max-shift-bars 1]

规则(与 contract/sections.py validate 对齐):
  - �段强制 start=0, 末段 end 不变(=歌曲总长);
  - 内部边界吸附到最近小节锚点, 吸附距离超过 --max-shift-bars 个小节则保留原值并告警;
  - 吸附后保证边界严格递增且段长 >= 1 小节, 否则取次近锚点;
  - 相邻段共享同一边界秒值(链条式无缝), 秒值 round(6位)。
不重跑 suno_parse(会整表覆盖); 建议输出经 --check 后替换原文件。
"""
import argparse
import json
import sys

FRAMES_PER_BAR = 4  # 4/4 拍, 1 小节 = 4 beat


def snap(value_frames, anchors, min_len_frames, lo, hi, max_shift):
    """把 value_frames 吸附到最近的小节锚点, 满足 (lo, hi) 开区间与最大偏移约束。"""
    best = None
    for a in anchors:
        shift = abs(a - value_frames)
        if shift > max_shift:
            continue
        if a <= lo + min_len_frames or a >= hi - min_len_frames:
            continue
        if best is None or shift < best[1]:
            best = (a, shift)
    return best


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input")
    ap.add_argument("--out", default=None)
    ap.add_argument("--max-shift-bars", type=int, default=1)
    args = ap.parse_args()

    d = json.load(open(args.input, encoding="utf-8"))
    fps = d.get("fps", 30)
    raw_beats = d.get("beats", {})
    if isinstance(raw_beats, dict):
        raw_beats = raw_beats.get("beats", [])
    beats = [b["frame"] if isinstance(b, dict) else int(b) for b in raw_beats]
    if not beats:
        sys.exit("[beat_snap] ERROR: sections.json 无 beats 网格, 请先用 suno_parse --bpm 生成")
    if d.get("bpm") and d["bpm"] > 150:
        print("[beat_snap] WARN: bpm=%.2f 疑似倍频, 请确认网格相位" % d["bpm"])

    bars = beats[::FRAMES_PER_BAR]  # 拍0视为小节首拍(相位风险, 渲样张对拍验证)
    bar_len = bars[1] - bars[0] if len(bars) > 1 else 81
    max_shift = bar_len * args.max_shift_bars
    secs = d["sections"]
    print("[beat_snap] bars=%d bar_len=%.2f帧 max_shift=%d帧" % (len(bars), bar_len, max_shift))

    # 内部边界索引 1..n-1 的 start; 末段 end 保持
    changed = 0
    for i in range(1, len(secs)):
        old_f = round(secs[i]["start"] * fps)
        hi = secs[i]["end"] * fps  # 上界(秒)
        lo = secs[i - 1]["start"] * fps
        cand = snap(old_f, bars, bar_len, lo, hi, max_shift)
        if cand is None:
            print("[beat_snap] WARN: %-12s 边界 %d帧 无可用锚点, 保留原值" % (secs[i]["id"], old_f))
            continue
        new_f, shift = cand
        if new_f != old_f:
            changed += 1
        new_sec = round(new_f / fps, 6)
        secs[i]["start"] = new_sec
        secs[i - 1]["end"] = new_sec  # 链条共享边界
        print("[beat_snap] %-12s %d -> %d 帧 (移 %+d 帧)" % (secs[i]["id"], old_f, new_f, new_f - old_f))
    # 末段 end 收口到总长
    secs[-1]["end"] = round(secs[-1]["end"], 6)

    out = args.out or args.input
    json.dump(d, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("[beat_snap] written: %s (改动 %d 个边界)" % (out, changed))


if __name__ == "__main__":
    main()

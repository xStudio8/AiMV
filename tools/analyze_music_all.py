# -*- coding: utf-8 -*-
"""批量分析 Assets/mv/Music 全部音频，并把 envelope 落到统一日志出口。

模块功能：
  1. 调 audio_analysis.run_batch 分析 Music 下全部 wav（含子目录）
  2. envelope (逐曲结果 + 汇总) 写 Saved/MV/Log/<日期>/s01_preprod/
  3. 对 examples/<歌>.json 已有段落表的歌曲，把实测 bpm/首拍/拍点写回，
     再调 generate_song_analysis 生成 song_analysis.json

用法（Scripts/MV 下）:
  python tools/analyze_music_all.py
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MV = os.path.dirname(HERE)
if MV not in sys.path:
    sys.path.insert(0, MV)

import mv_log
import audio_analysis

MUSIC_ROOT = os.path.join(MV, "..", "..", "Assets", "mv", "Music")


def main():
    results, lines = audio_analysis.run_batch(os.path.abspath(MUSIC_ROOT), 30, 60.0, 180.0)
    d = mv_log.log_dir(stage="s01_preprod")
    report = os.path.join(d, "AudioAnalysis_batch_all.txt")
    with open(report, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    envelope = os.path.join(d, "AudioAnalysis_batch_all.json")
    with open(envelope, "w", encoding="utf-8") as f:
        json.dump({"schema": "mv-report/v1", "generator": "analyze_music_all.py",
                   "results": results, "total": len(results)}, f,
                  ensure_ascii=False, indent=1)
    print("[BATCH] report -> %s" % report)
    print("[BATCH] envelope -> %s" % envelope)

    # 对 examples 已有段落表的歌曲写回实测拍点
    examples_dir = os.path.join(MV, "workflow", "s01_preprod", "examples")
    by_stem = {os.path.splitext(os.path.basename(r["file"]))[0]: r for r in results}
    n_written = 0
    missed = []
    for name in sorted(os.listdir(examples_dir)):
        if not name.endswith(".json"):
            continue
        song = name[:-5]
        stem = song.split("_", 1)[0]  # outfit_map 键可能带前缀
        r = by_stem.get(song) or by_stem.get(stem)
        if not r or r.get("level") == "FAIL":
            missed.append(song)
            continue
        spec_path = os.path.join(examples_dir, name)
        spec = json.load(open(spec_path, encoding="utf-8"))
        spec["bpm"] = r["bpm"]
        spec["audio"] = os.path.abspath(
            os.path.join(MV, "..", "..", "Assets", "mv", "Music", r["file"]))
        spec["beats"] = {"bpm": r["bpm"],
                         "first_downbeat_sec": r["first_downbeat_sec"],
                         "bpm_confidence": r.get("bpm_confidence"),
                         "beats": r["beats"],
                         "frame_interval": r.get("frame_interval")}
        with open(spec_path, "w", encoding="utf-8") as f:
            json.dump(spec, f, ensure_ascii=False, indent=1)
        n_written += 1
        print("[WRITE] %s bpm=%d beats=%d" % (
            song, spec["bpm"], len(spec["beats"]["beats"])))
    if missed:
        print("[MISS] %d 首无匹配音频(检查 Music 下文件名是否含歌名): %s" % (
            len(missed), ", ".join(missed)))
    print("[BATCH] written-back examples: %d" % n_written)


if __name__ == "__main__":
    main()

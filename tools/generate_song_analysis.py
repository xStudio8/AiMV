# -*- coding: utf-8 -*-
"""逐歌生成 song_analysis.json（mv_song_match.py 的输入契约）。

模块功能：从 examples/<歌>.json（秒制段落）+ 实测拍点（beats.bpm/first_downbeat_sec，
来自 tools/audio_analysis.py --write）转换出小节制 song_analysis.json：
  - bpm 取整（契约要求正整数）
  - label → tag 词表映射（INTRO→Intro / INTERLUDE→Instrumental / ...）
  - 秒 → 小节：bar_len = 60/bpm*beats_per_bar，从 first_downbeat_sec 起算
  - energy 按 label 兜底（INTRO 1 / VERSE 2 / PRECHORUS 3 / CHORUS 4 / INTERLUDE 2 / BRIDGE 3 / OUTRO 1）
输出: Saved/MV/Log/<日期>/s01_preprod/song_analysis/<歌>.json（mv_song_match --song 的输入）。

用法（Scripts/MV 下）:
  python tools/generate_song_analysis.py                # 全部 outfit_map 歌曲
  python tools/generate_song_analysis.py 雪落长安 青云之恋  # 指定歌曲
"""
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
MV = os.path.dirname(HERE)
if MV not in sys.path:
    sys.path.insert(0, MV)

OUT_DIR = os.path.join(MV, "..", "..", "Saved", "MV", "Log",
                       time.strftime("%Y%m%d"), "s01_preprod", "song_analysis")
OUTFIT_MAP = os.path.join(MV, "contract", "outfit_map.json")
EXAMPLES = os.path.join(MV, "workflow", "s01_preprod", "examples")

#: label → (tag, energy) 词表映射（tag 限 contract SECTION_TAGS）
LABEL_MAP = {
    "INTRO": ("Intro", 1),
    "VERSE": ("Verse", 2),
    "PRECHORUS": ("PreChorus", 3),
    "CHORUS": ("Chorus", 4),
    "INTERLUDE": ("Instrumental", 2),
    "BRIDGE": ("Bridge", 3),
    "OUTRO": ("Outro", 1),
}
BEATS_PER_BAR = 4


def normalize_tag(section_id, label):
    """按 id 前缀归一化 tag 词表（examples 的 id 规范、label 是 Suno 原始自由文本）。"""
    raw = (section_id or label or "").strip().upper()
    raw = re.sub(r"[\d\s_\-]+", "", raw)
    for prefix, tag in (("INTRO", "Intro"), ("VERSE", "Verse"), ("PRECHORUS", "PreChorus"),
                        ("CHORUS", "Chorus"),
                        ("INTERLUDE", "Instrumental"), ("BRIDGE", "Bridge"), ("OUTRO", "Outro")):
        if raw.startswith(prefix):
            return tag
    # Suno 元数据/杂项段（STYLE/VOCAL/MIX/INSTRUMENT/TITLE/INHALE/HOOK 等）按伴奏处理
    return "Instrumental"


def energy_for_tag(tag):
    return {"Intro": 1, "Verse": 2, "PreChorus": 3, "Chorus": 4,
            "Instrumental": 2, "Bridge": 3, "Outro": 1}.get(tag, 2)


def mood_for(light, energy):
    """段落 mood 推导（词表见 mv_song_match：night/aggressive/dreamy）。

    light 三档优先，energy 兜底：冷光→dreamy；暖/中性按能量二分。
    """
    if light == "cold":
        return "dreamy"
    return "night" if (energy or 0) <= 2 else "aggressive"


#: anim_preset → genre（打分维度：character/dance/stage 的 genre 标签命中）
PRESET_GENRE = {"battle": "rock", "sweet": "cpop", "lyric": "ballad", "mmd_dance": "pop"}


def convert(song, cfg):
    """examples json → song_analysis dict（秒 → 小节，实测 bpm 取整）。"""
    spec_path = os.path.join(EXAMPLES, song + ".json")
    fallback = False
    if not os.path.isfile(spec_path):
        # SECTIONS_ALIASES 同语义：彩虹节拍复用 sections.json（mv_pipeline_batch 同款别名）
        fallback = True
        spec_path = os.path.join(EXAMPLES, "sections.json")
    if not os.path.isfile(spec_path):
        return None, "examples json 缺失", fallback
    spec = json.load(open(spec_path, encoding="utf-8"))
    beats = spec.get("beats") or {}
    bpm_raw = beats.get("bpm") or spec.get("bpm")
    if not bpm_raw:
        return None, "无实测 BPM（先跑 tools/audio_analysis.py --song %s --write）" % song, fallback
    bpm = max(1, int(round(bpm_raw)))
    fdb = beats.get("first_downbeat_sec") or 0.0
    bar_len = 60.0 / bpm * BEATS_PER_BAR
    sections = []
    prev_end = 0
    if not isinstance(spec.get("sections"), list):
        return None, "sections 缺失或类型错误", fallback
    for sec in spec["sections"]:
        if not isinstance(sec, dict) or "start" not in sec or "end" not in sec:
            print("[WARN] %s 段缺 start/end, 跳段: %s" % (
                song, sec.get("id", sec.get("label"))) if isinstance(sec, dict) else "[WARN] 跳过非 dict 段")
            continue
        tag = normalize_tag(sec.get("id"), sec.get("label"))
        energy = energy_for_tag(tag)
        light = sec.get("light")
        start_bar = max(prev_end + 1, int(round((sec["start"] - fdb) / bar_len)) + 1)
        end_bar = max(start_bar, int(round((sec["end"] - fdb) / bar_len)) + 1)
        sections.append({"tag": tag, "start_bar": start_bar, "end_bar": end_bar,
                         "energy": energy, "mood": mood_for(light, energy)})
        prev_end = end_bar
    genre = PRESET_GENRE.get(cfg.get("anim_preset"), "pop")
    data = {
        "id": song,
        "wav_path": cfg.get("audio_src") or "",
        "bpm": bpm,
        "first_downbeat_sec": fdb,
        "beats_per_bar": BEATS_PER_BAR,
        "style": {"genre": genre, "vocal": "",
                  "mood": sorted({s["mood"] for s in sections}) or ["night"],
                  "instruments": []},
        "sections": sections,
    }
    if fallback:
        data["warnings"] = [
            "sections_bpm_not_measured: 复用 sections.json（彩虹节拍段落表），"
            "段落/BPM 非本曲实测"]
    return data, None, fallback


def main(argv=None):
    outfits = json.load(open(OUTFIT_MAP, encoding="utf-8"))
    songs = outfits.get("songs", outfits)
    wanted = [a for a in (argv or sys.argv[1:]) if a]
    if wanted:
        unknown = [w for w in wanted if w not in songs]
        if unknown:
            print("未在 outfit_map 中找到: %s" % ", ".join(unknown), file=sys.stderr)
            return 2
        songs = {k: songs[k] for k in wanted}
    os.makedirs(OUT_DIR, exist_ok=True)
    L = []
    n_ok = 0
    for song in sorted(songs):
        data, err, fallback = convert(song, songs[song])
        if err:
            L.append("[SKIP] %-8s %s" % (song, err))
            continue
        if fallback:
            print("[FALLBACK] %s 复用 sections.json（彩虹节拍段落表, 段落/BPM 非本曲实测）" % song)
        out = os.path.join(OUT_DIR, song + ".json")
        with open(out, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        n_ok += 1
        L.append("[OK  ] %-8s bpm=%d sections=%d -> %s" % (
            song, data["bpm"], len(data["sections"]), os.path.relpath(out, os.path.join(MV, ".."))))
    L.append("TOTAL=%d OK=%d" % (len(songs), n_ok))
    print("\n".join(L))
    return 0 if n_ok == len(songs) else 1


if __name__ == "__main__":
    sys.exit(main())

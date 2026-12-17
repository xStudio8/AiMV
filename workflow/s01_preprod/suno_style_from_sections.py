# -*- coding: utf-8 -*-
"""s01 前期: sections.json + BPM(/音频) → suno_style.json 最小生产者。

模块功能：按 s01 段落表的时间窗从 WAV 实测 RMS 能量（相对峰值归一化到 0..1）
写入 sections[].energy，供 s11 等下游数据驱动；音频缺失/解析失败回退 light
代理(cold=0.3/neutral=0.5/warm=0.85)。已有输出文件只补 bpm/sections/energy_source，
其余字段原样保留（避免覆盖 s01 已产出的歌词/曲风数据）。

默认输出：按 sections.json 的 song 经 contract/outfit_preset_map.json 派生 song_id，
写到 Scripts/MV/config/<song_id>/suno_style.json（无映射/无 config/ 时退回
workflow/s01_preprod/suno_style.json）；song_id 可由 --song-id 覆盖。

用法:
    python Scripts/MV/workflow/s01_preprod/suno_style_from_sections.py
    python Scripts/MV/workflow/s01_preprod/suno_style_from_sections.py \
        [--sections PATH] [--bpm N] [--song-id ID] [--out PATH] [--audio PATH] [--check PATH]
"""
import argparse
import json
import math
import os
import struct
import subprocess
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_MV = os.path.dirname(os.path.dirname(_HERE))  # Scripts/MV
if _MV not in sys.path:
    sys.path.insert(0, _MV)

from contract.paths import CONFIG_ROOT, PROJECT, SECTIONS_JSON, song_config_file  # noqa: E402

# 与 s11 pp_config 的回退表同口径（阶段之间不互相 import）
TONE_ENERGY = {"cold": 0.3, "neutral": 0.5, "warm": 0.85}
_OLD_STYLE = os.path.join(_HERE, "suno_style.json")
_AUDIO_DEFAULT = os.path.join(PROJECT, "Content", "MV", "Music", "彩虹节拍音频.wav")
_FFMPEG = os.path.join(PROJECT, "Plugins", "ue5-mmd-toolkit", "Tools", "ffmpeg", "ffmpeg.exe")
_SR, _HOP = 100, 0.5  # 与 acom/analyze_audio.py 同口径：100Hz 0.5s RMS 窗


def load(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _rms_curve(path):
    """ffmpeg 降采样 100Hz mono s16le → 0.5s RMS 曲线（复用 analyze_audio.energy_curve 思路）。"""
    ffmpeg = _FFMPEG if os.path.isfile(_FFMPEG) else "ffmpeg"
    raw = subprocess.check_output(
        [ffmpeg, "-hide_banner", "-loglevel", "error", "-i", path,
         "-ac", "1", "-ar", str(_SR), "-f", "s16le", "-"],
        stderr=subprocess.PIPE, timeout=300)
    n = len(raw) // 2
    samples = [s / 32768.0 for s in struct.unpack("<%dh" % n, raw[:n * 2])]
    win = int(_SR * _HOP)
    return [math.sqrt(sum(x * x for x in samples[i:i + win]) / win)
            for i in range(0, len(samples) - win + 1, win)]


def audio_energies(path, sections_doc):
    """按段落 start/end 时间窗取平均 RMS，相对峰值归一化到 0..1；返回 (energies, spread)。"""
    curve = _rms_curve(path)
    if not curve:
        raise ValueError("音频能量曲线为空")
    means = {}
    for s in sections_doc.get("sections") or []:
        if not isinstance(s, dict) or not s.get("id"):
            continue
        i0 = int(float(s["start"]) / _HOP)
        i1 = int(float(s["end"]) / _HOP)
        seg = curve[i0:i1] if i1 > i0 else curve[i0:i0 + 1]
        means[s["id"]] = sum(seg) / len(seg) if seg else 0.0
    peak = max(means.values()) if means else 0.0
    if peak <= 0:
        raise ValueError("音频分段能量无效")
    spread = (peak - min(means.values())) / peak
    return {k: round(v / peak, 4) for k, v in means.items()}, spread


def song_id_from_song(song):
    """歌名 → song_id：复用 contract 既有映射（与 s11 消费端同口径）。"""
    try:
        return load(os.path.join(_MV, "contract", "outfit_preset_map.json")).get(song)
    except (OSError, ValueError):
        return None


def build(sections_doc, bpm=None, song_id=None, existing=None,
          energies=None, energy_source=None):
    """生成含最小 schema 的 suno_style dict；多余字段从 existing 保留。

    energies=None 时沿用 light 代理（向后兼容 / 音频失败回退）。
    """
    secs = []
    for s in sections_doc.get("sections") or []:
        if not isinstance(s, dict) or not s.get("id"):
            continue
        tone = s.get("light") if s.get("light") in TONE_ENERGY else "neutral"
        energy = energies.get(s["id"]) if energies else None
        if energy is None:
            energy = TONE_ENERGY[tone]
        secs.append({"id": s["id"], "energy": energy})
    if not secs:
        raise ValueError("sections.json 无有效段落 id")
    bpm = float(bpm if bpm is not None else sections_doc.get("bpm") or 120)
    if bpm <= 0:
        raise ValueError("bpm 必须为正数")
    if bpm.is_integer():
        bpm = int(bpm)  # 保持整数 BPM 的原样，避免多余 diff
    style = dict(existing) if isinstance(existing, dict) else {}
    if song_id:
        style["song_id"] = song_id
    style["title"] = sections_doc.get("song")  # 元数据必须与源歌曲一致，供下游匹配
    style["bpm"] = bpm
    style["sections"] = secs  # 整体替换，重复运行不追加
    if energy_source:
        style["energy_source"] = energy_source
    return style


def selfcheck(doc, sections_doc=None):
    """最小 schema + 与源段落表对齐；失败直接 AssertionError。"""
    assert isinstance(doc, dict), "suno_style 根必须是对象"
    secs = doc.get("sections")
    assert isinstance(secs, list) and secs, "sections 必须是非空数组"
    ids = []
    for s in secs:
        assert isinstance(s, dict) and s.get("id"), "section 缺 id"
        e = s.get("energy")
        assert isinstance(e, (int, float)) and not isinstance(e, bool), \
            "%s.energy 必须是数字" % s["id"]
        assert 0.0 <= e <= 1.0, "%s.energy 越界: %s" % (s["id"], e)
        ids.append(s["id"])
    assert len(ids) == len(set(ids)), "section id 重复"
    bpm = doc.get("bpm")
    assert isinstance(bpm, (int, float)) and bpm > 0, "bpm 必须为正数"
    if sections_doc is not None:
        want = [s["id"] for s in sections_doc.get("sections") or []
                if isinstance(s, dict) and s.get("id")]
        assert ids == want, "段落 id 与 sections.json 不一致"
        assert doc.get("title") == sections_doc.get("song"), "suno_style 歌名与源不一致"
    return True


def default_out(song_id=None):
    if song_id and os.path.isdir(CONFIG_ROOT):
        return song_config_file(song_id, "suno_style")
    return _OLD_STYLE


def main(argv=None):
    p = argparse.ArgumentParser(description="sections.json + BPM → suno_style.json")
    p.add_argument("--sections", default=SECTIONS_JSON, help="段落表路径")
    p.add_argument("--bpm", type=float, default=None, help="覆盖 BPM（默认取段落表）")
    p.add_argument("--song-id", default=None, help="默认由 sections.json 歌名派生")
    p.add_argument("--out", default=None, help="输出路径（默认见模块说明）")
    p.add_argument("--audio", default=None,
                   help="WAV 路径（缺省自动探测 Content/MV/Music/彩虹节拍音频.wav）")
    p.add_argument("--check", metavar="PATH", help="只自检已有 suno_style.json，不写盘")
    a = p.parse_args(argv)

    if a.check:
        doc = load(a.check)
        selfcheck(doc)
        print("[suno_style] OK --check %s (%d sections, bpm=%g)"
              % (a.check, len(doc["sections"]), doc["bpm"]))
        return 0

    src = load(a.sections)
    sid = a.song_id or song_id_from_song(src.get("song"))
    out = a.out or default_out(sid)
    existing = load(out) if os.path.isfile(out) else None
    audio = a.audio if a.audio is not None else _AUDIO_DEFAULT
    energies, source = None, "light_proxy"
    if os.path.isfile(audio):
        try:
            energies, spread = audio_energies(audio, src)
            if spread < 0.05:
                # 平坦音频防护（审计 P0-2）: 峰值归一化噪声会让全段落成"高潮"
                # （bloom 拉满/全段浅景深），强制中性 0.5 并在 energy_source 标注。
                energies = {k: 0.5 for k in energies}
                source = "flat_audio_proxy:0.5"
                print("[suno_style] WARN 平坦音频(spread=%.3f)，energy 强制中性 0.5"
                      % spread, file=sys.stderr)
            else:
                source = "audio:" + os.path.basename(audio)
            print("[suno_style] %s spread=%.3f%s" % (
                source, spread, " (flat, peak-normalized)" if spread < 0.05 else ""))
        except Exception as exc:  # 任何解码失败都回退，不中断出片
            print("[suno_style] WARN 音频解析失败(%s): %s；回退 light 代理"
                  % (audio, exc), file=sys.stderr)
            energies, source = None, "light_proxy"
    else:
        print("[suno_style] WARN 音频不存在(%s)，回退 light 代理" % audio, file=sys.stderr)
    doc = build(src, a.bpm, sid, existing, energies, source)
    selfcheck(doc, src)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=2)
        f.write("\n")
    written = load(out)  # 落盘回读再自检，防序列化丢字段
    selfcheck(written, src)
    print("[suno_style] %s -> %s (%d sections, bpm=%g)"
          % (os.path.basename(a.sections), out, len(written["sections"]), written["bpm"]))
    for s in written["sections"]:
        print("  %-12s energy=%.2f" % (s["id"], s["energy"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

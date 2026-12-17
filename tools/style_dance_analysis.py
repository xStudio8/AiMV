# -*- coding: utf-8 -*-
"""阶段二分析：歌曲风格画像 + 模型舞蹈动作盘点。

模块功能（纯 Python，无 unreal/bpy）：
  A. 歌曲风格分析：对 outfit_map 每首歌，融合
     - 实测 BPM（examples/<歌>.json.beats.bpm，来自 tools/audio_analysis.py）
     - 文件名/路径风格关键词（genre/mood 词表，contract/mv_tag_dictionary.csv）
     推导 energy 档位与 anim_preset 建议，并与 outfit_map 现值比对验证
     （现值视为人工定案样本，用于校准规则）。
  B. 模型舞蹈动作盘点：逐模型统计可用舞蹈库——
     GASP 通用适配层（Retargeted_GASP_To_FBX）、模型专属适配层
     （Retargeted_GASP_To_<模型>）、VMD 舞蹈（Content/MV/Motions）、
     mv_library.csv 舞条目。

用法（Scripts/MV 下）:
  python tools/style_dance_analysis.py
报告: <项目>/Saved/MV/Log/<YYYYMMDD>/StyleDance_result.txt（mv_log 统一出口）
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MV = os.path.dirname(HERE)
if MV not in sys.path:
    sys.path.insert(0, MV)

import mv_log

PROJ = os.path.dirname(os.path.dirname(MV))
OUTFIT_MAP = os.path.join(MV, "contract", "outfit_map.json")
EXAMPLES = os.path.join(MV, "workflow", "s01_preprod", "examples")
MOTIONS_DIR = os.path.join(PROJ, "Content", "MV", "Motions")
ADAPTER_DIR = os.path.join(PROJ, "Content", "Characters", "Motions")

#: BPM -> energy 档位（mv_tag_dictionary 词表 energy 1-5）
def bpm_to_energy(bpm):
    if bpm is None:
        return None
    if bpm < 90:
        return 2
    if bpm < 120:
        return 3
    if bpm < 150:
        return 4
    return 5

#: anim_preset 建议规则（显式词优先于 genre 词，BPM 仅兜底；词表 battle/lyric/mmd_dance/sweet）
def preset_from_style(genre_text, energy):
    text = (genre_text or "").lower()
    if re.search(r"battle|武侠|战歌|摇滚|rock|电音|edm|metal", text):
        return "battle"
    if re.search(r"甜|sweet|romantic|可爱", text):
        return "sweet"
    if re.search(r"抒情|ballad|亲情|爱情|古风|国风|慢", text):
        return "lyric"
    # 无关键词时 BPM 兜底：慢歌→lyric，其余默认 MV 舞曲
    if energy is not None and energy <= 2:
        return "lyric"
    return "mmd_dance"


GENRE_WORDS = re.compile(
    r"摇滚|rock|古风|国风|武侠|电音|edm|抒情|ballad|说唱|hiphop|sweet|摇滚少年", re.I)
MOOD_WORDS = re.compile(
    r"战|甜|可爱|romantic|治愈|悲伤|melancholic|dreamy|aggressive|豪情", re.I)


def style_keywords(text):
    """从路径/文件名提取 (genre 词, mood 词) 列表。"""
    g = GENRE_WORDS.findall(text or "")
    m = MOOD_WORDS.findall(text or "")
    return [w.lower() for w in g], [w.lower() for w in m]


def uasset_count(path):
    if not os.path.isdir(path):
        return 0
    return sum(1 for _r, _d, fs in os.walk(path) for f in fs if f.endswith(".uasset"))


def model_name_from_mesh(char_mesh):
    """与 contract/sections.py 同语义：剥 SKM_/SK_ 前缀与 _Apose 后缀。"""
    name = char_mesh.rsplit("/", 1)[-1]
    low = name.lower()
    if low.endswith("_apose"):
        name = name[:-len("_apose")]
        low = name.lower()
    if low.startswith("skm_"):
        name = name[4:]
    elif low.startswith("sk_"):
        name = name[3:]
    return name


def main():
    outfits = json.load(open(OUTFIT_MAP, encoding="utf-8"))
    songs = outfits.get("songs", outfits)
    L = ["阶段二分析：歌曲风格 + 模型舞蹈动作", "=" * 70]

    # A. 歌曲风格分析
    L.append("")
    L.append("-- A. 歌曲风格画像（实测 BPM → energy → anim_preset 建议）")
    match_n = 0
    for song in sorted(songs):
        cfg = songs[song]
        spec_path = os.path.join(EXAMPLES, song + ".json")
        bpm = None
        if os.path.isfile(spec_path):
            spec = json.load(open(spec_path, encoding="utf-8"))
            bpm = (spec.get("beats") or {}).get("bpm") or spec.get("bpm")
        energy = bpm_to_energy(bpm)
        # 关键词只取歌名+音频源路径——严禁喂入 outfit_map 完整配置（会泄漏待预测的 anim_preset）
        audio_src = cfg.get("audio_src") or ""
        kw_g, kw_m = style_keywords(song + " " + audio_src)
        suggest = preset_from_style(song + " " + audio_src + " " + " ".join(kw_g + kw_m), energy)
        current = cfg.get("anim_preset")
        tag = "OK" if suggest == current else "DIFF"
        if suggest == current:
            match_n += 1
        L.append("[%s] %-8s bpm=%-7s energy=%-4s preset=%-9s 建议=%-9s 关键词=%s" % (
            tag, song, bpm if bpm is not None else "-", energy or "-",
            current, suggest, ",".join(sorted(set(kw_g + kw_m))) or "-"))
    L.append("-- 风格建议与现值一致率: %d/%d" % (match_n, len(songs)))

    # B. 模型舞蹈动作盘点
    L.append("")
    L.append("-- B. 模型舞蹈动作盘点")
    adapter_base = os.path.join(ADAPTER_DIR, "Retargeted_GASP_To_FBX")
    shared = uasset_count(adapter_base)
    L.append("[共享层] Retargeted_GASP_To_FBX: %d 支（全模型通用）" % shared)
    L.append("[专属层] Retargeted_AnimationSample: %d 支（官方短片动画）" % uasset_count(os.path.join(ADAPTER_DIR, "Retargeted_AnimationSample")))
    models = sorted({model_name_from_mesh(v.get("char_mesh", "")) for v in songs.values()})
    for m in models:
        specific = uasset_count(os.path.join(ADAPTER_DIR, "Retargeted_GASP_To_" + m))
        vmd_dirs = [d for d in (os.listdir(MOTIONS_DIR) if os.path.isdir(MOTIONS_DIR) else [])
                    if os.path.isdir(os.path.join(MOTIONS_DIR, d))]
        vmd_n = sum(uasset_count(os.path.join(MOTIONS_DIR, d)) for d in vmd_dirs)
        L.append("[模型 ] %-16s 专属适配层=%-4d VMD=%-4d 通用层=%d 可用" % (m, specific, vmd_n, shared))

    out = mv_log.report_path("StyleDance_result.txt")
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    print("\n".join(L))
    print("REPORT=%s" % out)
    return 0


if __name__ == "__main__":
    sys.exit(main())

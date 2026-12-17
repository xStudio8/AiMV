# -*- coding: utf-8 -*-
"""按歌曲类型各选一首，跑完整分析链并落盘。

模块功能：
  1. GENRES: 每个类型目录挑一首代表 wav
  2. audio_analysis.analyze 分析 bpm/首拍/时长/拍点，逐曲写
     Saved/MV/Log/<日期>/s01_preprod/<类型>/analysis_<歌>.json
  3. examples 里已有段落表的歌曲：写回实测拍点并生成 song_analysis.json
     （否则跳过，提示需先补段落表）

用法（Scripts/MV 下）:
  python tools/analyze_by_genre.py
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

MUSIC = os.path.abspath(os.path.join(MV, "..", "..", "Assets", "mv", "Music"))
EXAMPLES = os.path.join(MV, "workflow", "s01_preprod", "examples")

GENRES = {
    "Rock":            r"Rock/Punk/SoldOut-SellOut.wav",
    "other":           r"other/凤凰城迎宾曲-马丹.wav",
    "仙侠-星河长歌":     r"仙侠-星河长歌/国潮抒情-逍遥.剑仙-男.wav",
    "军事-书剑长歌":     r"军事-书剑长歌/书剑长歌.书生志.wav",
    "古曲今唱":         r"古曲今唱/女驸马/黄梅戏-女驸马-R&B-Plus.wav",
    "家国-中华龙魂":     r"家国-中华龙魂/国潮-中华龙魂-晚会版.wav",
    "待发布":           r"待发布/DarkGhost.wav",
    "情-亲情-友情":     r"情-亲情-友情/最初的翅膀-抒情版.wav",
    "情-爱情-虐恋-微甜":  r"情-爱情-虐恋-微甜/梦幻诛仙-青云之恋-爱情甜歌-女.wav",
    "文学":             r"文学/国学-红楼梦/红楼梦-林黛玉-潇湘仙子歌.wav",
    "武侠江湖":         r"武侠江湖/国潮-少年游-轻摇滚-说唱.wav",
    "电音-国潮":        r"电音-国潮/dj-少年游2.wav",
    "禅-壁上观":        r"禅-壁上观/国潮-壁上观.灵隐寺.wav",
    "群体-上班族":      r"群体-上班族/加班血泪/加班血泪-女声-流行戏腔.wav",
    "群体-中年老年":    r"群体-中年老年/最炫广场舞.wav",
    "群体-青年学生":    r"群体-青年学生/国潮电音-元素周期表-说唱-Fix.wav",
    "英雄列传":        r"英雄列传-花木兰-薛仁贵/国风流行-花木兰-她卸甲我登场.wav",
    "运营活动":         r"运营活动/我-请先说你好.wav",
    "霓裳羽衣舞曲":     r"霓裳羽衣舞曲/国潮-霓裳羽衣舞曲-仙乐版.wav",
}


def song_name(wav_rel):
    """音频文件名 → 歌名（去扩展名与常见后缀尾巴）。"""
    return os.path.splitext(os.path.basename(wav_rel))[0]


def main():
    out_root = mv_log.log_dir(stage="s01_preprod")
    summary = []
    for genre, rel in GENRES.items():
        wav = os.path.join(MUSIC, rel)
        d = os.path.join(out_root, genre)
        os.makedirs(d, exist_ok=True)
        if not os.path.isfile(wav):
            summary.append({"genre": genre, "level": "FAIL", "error": "音频不存在"})
            continue
        try:
            r = audio_analysis.analyze(wav, 30)
        except Exception as e:
            summary.append({"genre": genre, "level": "FAIL", "error": str(e)})
            continue
        level, problems = audio_analysis.verify_result(r, 60.0, 180.0)
        r["genre"] = genre
        r["wav_rel"] = rel
        r["level"] = level
        r["problems"] = problems
        with open(os.path.join(d, "analysis_%s.json" % song_name(rel)), "w",
                  encoding="utf-8") as f:
            json.dump(r, f, ensure_ascii=False, indent=1)
        # examples 有段落表的歌: 写回实测拍点 + 生成 song_analysis
        song = song_name(rel).split("-")[0].split(".")[0]
        spec_path = os.path.join(EXAMPLES, song + ".json")
        generated = ""
        if os.path.isfile(spec_path):
            spec = json.load(open(spec_path, encoding="utf-8"))
            spec["bpm"] = r["bpm"]
            spec["beats"] = {"bpm": r["bpm"],
                             "first_downbeat_sec": r["first_downbeat_sec"],
                             "beats": r["beats"],
                             "frame_interval": r.get("frame_interval")}
            with open(spec_path, "w", encoding="utf-8") as f:
                json.dump(spec, f, ensure_ascii=False, indent=2)
            import generate_song_analysis as g
            g.OUT_DIR = os.path.join(out_root, genre)
            data, err, _fallback = g.convert(song, {"audio_src": wav})
            if err:
                generated = "GEN_SKIP(%s)" % err
            elif _fallback:
                generated = "GEN_FALLBACK(复用 sections.json)"
            else:
                out = os.path.join(g.OUT_DIR, song + ".json")
                with open(out, "w", encoding="utf-8") as f:
                    json.dump(data, f, ensure_ascii=False, indent=1)
                generated = "GEN_OK(%d 段)" % len(data["sections"])
        summary.append({"genre": genre, "level": level, "bpm": round(r["bpm"], 1),
                        "duration": round(r["duration_sec"], 1), "generated": generated,
                        "problems": problems})

    d = mv_log.log_dir(stage="s01_preprod")
    rep = os.path.join(d, "analyze_by_genre_report.txt")
    with open(rep, "w", encoding="utf-8") as f:
        for s in summary:
            f.write(json.dumps(s, ensure_ascii=False) + "\n")
    for s in summary:
        print("[%s] %-12s bpm=%-6s %s" % (s["level"], s["genre"],
                                          s.get("bpm", "-"), s.get("generated", "")))
    print("TOTAL=%d report=%s" % (len(summary), rep))


main()

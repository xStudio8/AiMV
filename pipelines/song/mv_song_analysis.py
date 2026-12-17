# -*- coding: utf-8 -*-
"""歌曲分析文档（song_analysis.json）的结构定义与校验。

对应 Docs/AI动画工作流-UE.md 第二部分：Suno 格式的歌曲分析（BPM / 首拍 / 段落表）。
纯 Python，不 import unreal；日志统一走 Scripts/MV/mv_log.py。
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys

_MV_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _MV_ROOT not in sys.path:
    sys.path.insert(0, _MV_ROOT)

from mv_log import write_report  # noqa: E402

#: 段落类型默认参数（小节数 / 能量档位），用于 --from-suno 生成骨架
SECTION_DEFAULTS = {
    "Intro":     (4, 1),
    "Verse":     (8, 2),
    "PreChorus": (4, 3),
    "Chorus":    (8, 4),
    "Drop":      (8, 5),
    "Bridge":    (4, 3),
    "Outro":     (4, 1),
    "Instrumental": (4, 2),
}

#: Suno 结构标签 → 规范段落名（norm 已剥掉非 a-z 字符，带数字变体自动归一）
_TAG_ALIAS = {
    "intro": "Intro", "outro": "Outro", "verse": "Verse",
    "prechorus": "PreChorus", "build": "PreChorus",
    "chorus": "Chorus", "hook": "Chorus", "refrain": "Chorus",
    "drop": "Drop", "bridge": "Bridge", "break": "Bridge",
    "breakdown": "Bridge", "interlude": "Bridge", "solo": "Bridge",
    "instrumental": "Instrumental",
}

#: 合法段落词表（与 contract/mv_tag_dictionary.csv 的 section 维度一致）
SECTION_TAGS = set(SECTION_DEFAULTS) | {"Instrumental"}

_STRUCT_RE = re.compile(r"^\s*\[([^\[\]]+)\]\s*$")


def validate_song_analysis(data) -> list:
    """校验 song_analysis 结构，返回错误列表（空列表 = 通过）。"""
    errors = []

    def _err(msg):
        errors.append(msg)

    if not isinstance(data, dict):
        return ["song_analysis 顶层必须是 object"]

    for key in ("id", "wav_path", "bpm", "first_downbeat_sec",
                "beats_per_bar", "style", "sections"):
        if key not in data:
            _err(f"缺少必填字段: {key}")

    if not isinstance(data.get("id"), str) or not data.get("id"):
        _err("id 必须是非空字符串")
    if not isinstance(data.get("wav_path"), str) or not data.get("wav_path"):
        _err("wav_path 必须是非空字符串")
    bpm = data.get("bpm")
    if not isinstance(bpm, int) or isinstance(bpm, bool) or bpm <= 0:
        _err("bpm 必须是正整数")
    fdb = data.get("first_downbeat_sec")
    if (not isinstance(fdb, (int, float)) or isinstance(fdb, bool)
            or fdb < 0 or fdb != fdb or fdb == float("inf")):  # 过滤 NaN 与 inf
        _err("first_downbeat_sec 必须是非负数")
    bpb = data.get("beats_per_bar")
    if not isinstance(bpb, int) or isinstance(bpb, bool) or bpb <= 0:
        _err("beats_per_bar 必须是正整数")

    style = data.get("style")
    if not isinstance(style, dict):
        _err("style 必须是 object")
    else:
        for key in ("genre", "vocal"):
            if not isinstance(style.get(key), str):
                _err(f"style.{key} 必须是字符串")
        for key in ("mood", "instruments"):
            val = style.get(key)
            if not isinstance(val, list) or not all(isinstance(v, str) for v in val):
                _err(f"style.{key} 必须是字符串数组")

    sections = data.get("sections")
    if not isinstance(sections, list) or not sections:
        _err("sections 必须是非空数组")
    else:
        last_end = 0
        for idx, sec in enumerate(sections):
            where = f"sections[{idx}]"
            if not isinstance(sec, dict):
                _err(f"{where} 必须是 object")
                continue
            tag = sec.get("tag")
            if not isinstance(tag, str) or not tag:
                _err(f"{where}.tag 必须是非空字符串")
            elif tag not in SECTION_TAGS:
                _err(f"{where}.tag 不在词表内（允许值: {sorted(SECTION_TAGS)}）: {tag!r}")
            start, end = sec.get("start_bar"), sec.get("end_bar")
            if not isinstance(start, int) or isinstance(start, bool) or start < 1:
                _err(f"{where}.start_bar 必须是 >=1 的整数")
            if not isinstance(end, int) or isinstance(end, bool) or end < 1:
                _err(f"{where}.end_bar 必须是 >=1 的整数")
            if isinstance(start, int) and isinstance(end, int) and start > end:
                _err(f"{where} start_bar({start}) > end_bar({end})")
            elif isinstance(start, int) and start <= last_end:
                _err(f"{where} 与上一段重叠（start_bar={start} <= 上一段 end_bar={last_end}）")
            # 非法段（start>end）不推进基线，避免污染后续重叠判定；
            # start 非整数时跳过比较，防止 TypeError 崩掉校验器
            if isinstance(end, int) and isinstance(start, int) and end > start:
                last_end = max(last_end, end)
            energy = sec.get("energy")
            if not isinstance(energy, int) or isinstance(energy, bool) or not 1 <= energy <= 5:
                _err(f"{where}.energy 必须是 1..5 的整数")
            if not isinstance(sec.get("mood"), str):
                _err(f"{where}.mood 必须是字符串")
    return errors


def song_analysis_from_suno(lyrics_text, song_id="SUNO", bpm=None, wav_path=""):
    """从带 Suno 结构标签的歌词文本生成 song_analysis 骨架。

    段落小节数与能量按 SECTION_DEFAULTS 的默认值填充，需人工确认/修改。
    """
    sections = []
    cursor = 0
    for line in lyrics_text.splitlines():
        m = _STRUCT_RE.match(line)
        if not m:
            continue
        raw = m.group(1).strip()
        norm = re.sub(r"[^a-z]", "", raw.lower())
        # 未知标签兜底为 Bridge（间奏性质），保证产物始终通过词表白名单校验
        tag = _TAG_ALIAS.get(norm, "Bridge")
        bars, energy = SECTION_DEFAULTS.get(tag, (4, 3))
        cursor += 1
        sections.append({"tag": tag, "start_bar": cursor,
                         "end_bar": cursor + bars - 1,
                         "energy": energy, "mood": ""})
        cursor += bars - 1
    # 无任何结构标签时给一个整体 Verse
    if not sections:
        sections.append({"tag": "Verse", "start_bar": 1, "end_bar": 8,
                         "energy": 2, "mood": ""})

    analysis = {
        "id": song_id,
        "wav_path": wav_path,
        "bpm": bpm if isinstance(bpm, int) and bpm > 0 else 120,
        "first_downbeat_sec": 0.0,
        "beats_per_bar": 4,
        "style": {"genre": "", "mood": [], "vocal": "", "instruments": []},
        "sections": sections,
    }
    return analysis


def _selftest():
    """内嵌自检：合法 / 非法样例各一。"""
    ok = song_analysis_from_suno(
        "[Intro]\n[Verse]\nla la\n[Chorus]\n[Bridge]\n[Outro]\n",
        song_id="T1", bpm=118, wav_path="D:/MV/T1.wav")
    errs = validate_song_analysis(ok)
    assert not errs, errs

    bad = {"id": "", "bpm": 0, "first_downbeat_sec": -1, "beats_per_bar": 0,
           "style": {"genre": 1, "mood": "x", "vocal": 2, "instruments": {}}}
    errs = validate_song_analysis(bad)
    assert any("id" in e for e in errs) and any("bpm" in e for e in errs), errs
    assert len(errs) >= 8, errs

    overlap = dict(ok)
    overlap["sections"] = [dict(ok["sections"][0]), dict(ok["sections"][1])]
    overlap["sections"][1]["start_bar"] = 1
    errs = validate_song_analysis(overlap)
    assert any("重叠" in e for e in errs), errs
    print("mv_song_analysis selftest: PASS "
          f"(valid errors=0, invalid errors={len(errs)} confirmed)")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="song_analysis.json 校验 / Suno 骨架生成")
    parser.add_argument("--json", help="待校验的 song_analysis.json 路径")
    parser.add_argument("--from-suno", help="带 Suno 结构标签的歌词文件（或直接传歌词文本）")
    parser.add_argument("--id", default="SUNO", help="生成的歌曲 ID")
    parser.add_argument("--bpm", type=int, default=None)
    parser.add_argument("--out", help="生成的骨架写入该路径")
    args = parser.parse_args(argv)

    lines = []
    code = 0
    if args.json:
        try:
            with open(args.json, "r", encoding="utf-8-sig") as fh:
                data = json.load(fh)
        except (OSError, ValueError) as exc:
            print(f"[SongAnalysis] FAIL 读取/解析 {args.json}: {exc}")
            try:
                write_report("SongAnalysis_result.txt",
                             f"[SongAnalysis] FAIL {args.json}: {exc}\n")
            except OSError:
                pass
            return 1
        errors = validate_song_analysis(data)
        verdict = "PASS" if not errors else "FAIL"
        lines.append(f"[SongAnalysis] {verdict} {args.json}")
        for e in errors:
            lines.append(f"  - {e}")
        print(lines[0])
        for e in errors:
            print("  -", e)
        code = 0 if not errors else 1
    if args.from_suno:
        src = args.from_suno
        try:
            if os.path.isfile(src):
                with open(src, "r", encoding="utf-8-sig") as fh:
                    text = fh.read()
            else:
                text = src
            skeleton = song_analysis_from_suno(text, song_id=args.id, bpm=args.bpm)
        except OSError as exc:
            print(f"[SongAnalysis] FAIL 读取歌词 {src}: {exc}")
            return 1
        errors = validate_song_analysis(skeleton)
        rendered = json.dumps(skeleton, ensure_ascii=False, indent=2)
        print(rendered)
        lines.append(f"[SongAnalysis] skeleton from suno: "
                     f"{len(skeleton['sections'])} sections, validate="
                     + ("PASS" if not errors else f"FAIL {errors}"))
        if args.bpm is None:
            lines.append("[SongAnalysis] NOTE: bpm 为默认值 120，"
                         "卡点精度依赖真实 BPM，需人工复核")
        if args.out:
            with open(args.out, "w", encoding="utf-8") as fh:
                fh.write(rendered + "\n")
            lines.append(f"[SongAnalysis] written -> {args.out}")
        # 骨架本就缺 wav_path/style 等人工补填字段，校验结果仅提示，不作为退出码；
        # 但 --json 校验的失败码必须保留
        if code != 1:
            code = 0
    try:
        write_report("SongAnalysis_result.txt", "\n".join(lines) + "\n")
    except OSError:
        pass
    return code


if __name__ == "__main__":
    if len(sys.argv) <= 1:
        raise SystemExit(_selftest())
    raise SystemExit(main())

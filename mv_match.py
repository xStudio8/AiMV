# -*- coding: utf-8 -*-
"""MV 资产匹配统一打分模块。

模块功能：消除 `pipelines/song/mv_song_match.py` 与 `tools/compose_mv_stage.py`
两套分叉的“歌曲特征 → 库条目”打分实现。权重、硬过滤与回退全部来自
`contract.match_policy.load_policy()`，代码内不保留第二套权重常量。提供：
  - normalize_tag / normalize_tags：strip + casefold + 中文别名归一
  - hit_score：单维度命中打分（genre/mood/section）
  - score_entry / pick / pick_top：确定性选择与零分 default 回退
  - trace：命中标签、权重与回退原因，供 notes/报告审计
"""
from __future__ import annotations

import json
import os
import sys

_MV_ROOT = os.path.dirname(os.path.abspath(__file__))
if _MV_ROOT not in sys.path:
    sys.path.insert(0, _MV_ROOT)

from contract.match_policy import load_policy  # noqa: E402

_ALIAS = {
    "抒情": "ballad", "情歌": "ballad", "慢歌": "ballad",
    "国风": "cpop", "古风": "cpop", "中国风": "cpop",
    "摇滚": "rock", "金属": "rock",
    "流行": "pop", "电子": "pop",
    "narrative": "ballad",
}
_DIM_ALIAS = {"genres": "genre", "moods": "mood", "sections": "section"}
_PLURAL = {"genre": "genres", "mood": "moods", "section": "sections"}


def normalize_tag(tag):
    """tag 归一：strip + casefold + 中文/别名映射到统一英文词表。"""
    value = (tag or "").strip().casefold()
    return _ALIAS.get(value, value)


def normalize_tags(tags):
    return [normalize_tag(tag) for tag in (tags or []) if tag]


def _energy_of(analysis):
    """整歌代表能量：取各段 energy 的最大值（缺失/非数值段按 0 计）。"""
    values = []
    for section in analysis.get("sections") or []:
        try:
            values.append(float(section.get("energy", 0) or 0))
        except (TypeError, ValueError):
            values.append(0.0)
    return max(values) if values else 0.0


def _weights(weights=None, policy=None):
    """把策略权重映射为打分维度；调用方可用显式 weights 覆盖（如 manifest）。"""
    resolved = policy or load_policy()
    base = {
        "genre": resolved["weights"]["genre"],
        "mood": resolved["weights"]["mood"],
        "energy_interval": resolved["weights"]["energy"],
        "section": resolved["weights"]["section"],
    }
    if weights:
        for key, value in weights.items():
            if key == "energy":
                base["energy_interval"] = value
            elif key in base:
                base[key] = value
    return base


def _tag_values(tags, dim):
    canonical = _DIM_ALIAS.get(dim, dim)
    raw = tags.get(canonical)
    if raw is None:
        raw = tags.get(_PLURAL.get(canonical, canonical))
    if raw is None:
        raw = tags.get(dim)
    if isinstance(raw, str):
        return [raw]
    if isinstance(raw, (list, tuple, set)):
        return list(raw)
    return []


def hit_score(tags, dim, values, weights=None, policy=None):
    """单维度命中加权分；manifest 的复数标签键与 CSV 的单数键均支持。"""
    canonical = _DIM_ALIAS.get(dim, dim)
    if canonical not in {"genre", "mood", "section"}:
        return 0
    wanted = set(normalize_tags(values))
    hits = {normalize_tag(v) for v in _tag_values(tags, dim)
            if normalize_tag(v) in wanted}
    return _weights(weights, policy)[canonical] * len(hits)


def score_entry(entry, analysis, weights=None, policy=None):
    """条目打分。返回 (score, detail)；detail 记录权重、命中标签与回退线索。"""
    resolved = policy or load_policy()
    effective = _weights(weights, resolved)
    tags = entry.get("tags") or {}
    style = analysis.get("style") or {}
    detail = {"genre": 0, "mood": 0, "energy_interval": 0, "section": 0,
              "matched": {"genres": [], "moods": [], "sections": [], "energy": None},
              "weights": dict(effective)}

    genre = normalize_tag(style.get("genre") or "")
    genres = sorted({normalize_tag(v) for v in _tag_values(tags, "genre")})
    if genre and genre in genres:
        detail["genre"] = effective["genre"]
        detail["matched"]["genres"] = [genre]

    moods = sorted({normalize_tag(v) for v in style.get("mood") or [] if v})
    entry_moods = sorted({normalize_tag(v) for v in _tag_values(tags, "mood")})
    overlap = sorted(set(moods) & set(entry_moods))
    if overlap:
        detail["mood"] = effective["mood"] * len(overlap)
        detail["matched"]["moods"] = overlap

    energy = _energy_of(analysis)
    interval = tags.get("energy")
    if interval:
        try:
            low, high = float(interval[0]), float(interval[1])
            if low <= energy <= high:
                detail["energy_interval"] = effective["energy_interval"]
                detail["matched"]["energy"] = energy
        except (TypeError, ValueError, IndexError):
            pass

    sections = sorted({normalize_tag(s.get("tag") or "")
                       for s in (analysis.get("sections") or []) if s})
    entry_sections = sorted({normalize_tag(v) for v in _tag_values(tags, "section")})
    overlap_sections = sorted(set(sections) & set(entry_sections))
    if overlap_sections:
        detail["section"] = effective["section"]
        detail["matched"]["sections"] = overlap_sections

    return sum(detail[key] for key in ("genre", "mood", "energy_interval", "section")), detail


def pick(entries, analysis, weights=None, policy=None):
    """确定性选库：返回 (entry, how, trace)；零分回退 default 并留痕。"""
    chosen = pick_top(entries, analysis, k=1, weights=weights, policy=policy)
    if not chosen:
        return None, "no-entry", []
    entry, how, trace = chosen[0]
    return entry, how, trace


def pick_top(entries, analysis, k=1, weights=None, policy=None):
    """返回前 k 个**不同**条目 [(entry, how, trace)]。

    正分条目按 (-score, name) 排序优先；不足 k 个时用 default 条目补位。
    trace 为全部候选的分项明细，含权重与命中标签，供报告审计回退原因。
    """
    scored = []
    for entry in entries:
        score, detail = score_entry(entry, analysis, weights=weights, policy=policy)
        scored.append((score, entry.get("name", ""), entry, detail))
    scored.sort(key=lambda item: (-item[0], item[1]))
    trace = [{"name": name, "score": score, "detail": detail}
             for score, name, _entry, detail in scored]

    chosen, seen = [], set()
    for source in ([item for item in scored if item[0] > 0],
                   [item for item in scored if item[2].get("default")]):
        for idx, (score, name, entry, _detail) in enumerate(source):
            if len(chosen) >= k:
                return chosen
            key = name or entry.get("asset") or ("#%d" % idx)
            if key in seen:
                continue
            seen.add(key)
            how = "tag-match(%d)" % score if score > 0 else "default"
            chosen.append((entry, how, trace))
    return chosen


def load_manifest(path=None):
    if path is None:
        path = os.path.join(_MV_ROOT, "asset", "library_manifest.json")
    with open(path, encoding="utf-8") as f:
        return json.load(f)

# -*- coding: utf-8 -*-
"""歌曲库只读索引分析器。

模块功能：扫描 `Assets/mv/Music`，按扩展名区分音频/文档/成片/非音乐残留，
从文件名与歌曲 Markdown 提取 BPM/Key/Genre/Language/Vocal/段落元数据，
与 `Scripts/MV/config/` 及 `_batch_manifest.json` 对齐，输出 `mv-song-index/v1`
可复跑报告。全程只读音乐库与配置；版权与重复版本只做启发式标记，不改写来源。
"""
from __future__ import annotations

import argparse
import difflib
import json
import os
import re
import sys
import unicodedata
from collections import defaultdict
from datetime import datetime

_HERE = os.path.dirname(os.path.abspath(__file__))
_MV = os.path.dirname(os.path.dirname(_HERE))
if _MV not in sys.path:
    sys.path.insert(0, _MV)

from contract import paths  # noqa: E402

AUDIO_EXT = {".mp3", ".wav", ".m4a"}
VIDEO_EXT = {".mp4"}
DOC_EXT = {".md"}
SKIP_SOURCE_DIRS = {"00课程", "art"}
RIGHTS_MARKERS = ("billieeilish", "wildflower", "linkpark", "初音未来",
                  "甩葱歌", "xjapan", "machineheart", "gasoline")

_BPM_RE = re.compile(r"(?:Tempo\s*:\s*)?(\d+(?:\.\d+)?)\s*BPM", re.I)
_KEY_RE = re.compile(r"Key\s*:\s*([A-Ga-g][#b♯♭]?\s*(?:minor|major|小调|大调))", re.I)
_GENRE_RE = re.compile(r"Genre\s*:\s*([^\n\r]+)", re.I)
_LANGUAGE_RE = re.compile(r"Language\s*:\s*([^\n\r]+)", re.I)
_VOCAL_RE = re.compile(r"Vocal(?:\s+Type)?\s*:\s*([^\n\r]+)", re.I)
_ENERGY_RE = re.compile(r"Overall\s+Energy\s*:\s*([A-Za-z]+)", re.I)
_SECTION_RE = re.compile(
    r"^\s*[\[【]\s*(Intro|Outro|Verse(?:\s*\d+)?|Pre[-\s]?Chorus|Chorus|Drop|"
    r"Bridge|Interlude|Spoken\s+Word|引子|主歌(?:\d+)?|预副歌|副歌(?:\d+)?|桥段)",
    re.I | re.M)


def classify_file(path):
    """按扩展名分类：audio / document / video / other。"""
    ext = os.path.splitext(str(path))[1].casefold()
    if ext in AUDIO_EXT:
        return "audio"
    if ext in DOC_EXT:
        return "document"
    if ext in VIDEO_EXT:
        return "video"
    return "other"


def normalize_title(value):
    """标题归一：NFKC、去扩展/版本后缀、去标点空格，用于稳定分组。"""
    text = unicodedata.normalize("NFKC", str(value or "")).strip().casefold()
    text = re.sub(r"\.(?:mp3|wav|m4a|mp4|md)$", "", text)
    for suffix in ("-lyc", "-suno", "-歌词", "-制作文档", "制作文档",
                   "-歌唱技巧", "-文艺", "-古风", "-版本"):
        text = re.sub(re.escape(suffix) + r"$", "", text)
    return re.sub(r"[\s\(\)\[\]【】《》:：·,，.。_\-—]+", "", text)


def _clean_inline(value):
    """Metadata 行常以 ` | ` 并列多个字段，只取本字段第一段。"""
    return re.split(r"\s*[|｜]\s*", value.strip())[0].strip()


def _section_tag(raw):
    value = re.sub(r"\s*\d+\s*$", "", raw.strip()).casefold()
    if value.startswith("verse") or value.startswith("主歌"):
        return "Verse"
    if value.startswith("pre") or value.startswith("预副歌"):
        return "PreChorus"
    if value.startswith("chorus") or value.startswith("drop") or value.startswith("副歌"):
        return "Chorus"
    if value.startswith("bridge") or value.startswith("桥段"):
        return "Bridge"
    if value.startswith("intro") or value.startswith("引子"):
        return "Intro"
    if value.startswith("outro"):
        return "Outro"
    if value.startswith("interlude"):
        return "Interlude"
    if value.startswith("spoken"):
        return "SpokenWord"
    return raw.strip()


def extract_metadata(text):
    """从歌曲 Markdown 文本提取结构化元数据；缺失字段不写入。"""
    meta = {}
    match = _BPM_RE.search(text or "")
    if match:
        meta["bpm"] = float(match.group(1)) if "." in match.group(1) else int(match.group(1))
    match = _KEY_RE.search(text or "")
    if match:
        meta["key"] = match.group(1).strip()
    match = _GENRE_RE.search(text or "")
    if match:
        meta["genre"] = _clean_inline(match.group(1))
    match = _LANGUAGE_RE.search(text or "")
    if match:
        meta["language"] = _clean_inline(match.group(1))
    match = _VOCAL_RE.search(text or "")
    if match:
        meta["vocal"] = _clean_inline(match.group(1))
    match = _ENERGY_RE.search(text or "")
    if match:
        meta["energy"] = match.group(1).casefold()
    sections = []
    for match in _SECTION_RE.finditer(text or ""):
        tag = _section_tag(match.group(1))
        if tag not in sections:
            sections.append(tag)
    if sections:
        meta["sections"] = sections
    return meta


def _extract_title(text, fallback):
    for pattern in (r"^《([^》]+)》", r"^\[Title:\s*([^\]]+)\]", r"^#\s+(.+?)\s*$"):
        match = re.search(pattern, text or "", re.I | re.M)
        if match:
            return match.group(1).strip()
    return fallback


def _read_text(path):
    try:
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def _load_json(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _config_metadata(data):
    meta = {}
    collections = [data]
    if isinstance(data.get("style"), dict):
        collections.append(data["style"])
    for source in collections:
        for key in ("bpm", "key", "genre", "language", "vocal", "sections"):
            if key in source:
                meta[key] = source[key]
    return meta


def _song_id_for(title, config_by_title):
    key = normalize_title(title)
    return config_by_title.get(key) or key or "song_%s" % abs(hash(key)) % 100000


def _candidate_paths(original, all_paths):
    """按文件名精确匹配优先，其次按归一化词相似度给候选；最多 5 条。"""
    target = os.path.basename(str(original))
    exact = sorted(p for p in all_paths if os.path.basename(p).casefold() == target.casefold())
    if exact:
        return exact[:5]
    wanted = normalize_title(os.path.splitext(target)[0])
    scored = []
    for path in all_paths:
        ratio = difflib.SequenceMatcher(
            None, normalize_title(os.path.splitext(path)[0]), wanted).ratio()
        if ratio >= 0.72:
            scored.append((-ratio, path))
    scored.sort()
    return [path for _score, path in scored[:5]]


def _new_item(song_id, title):
    return {
        "song_id": song_id,
        "title": title,
        "sources": [],
        "metadata": {},
        "config_status": "unconfigured",
        "candidate_paths": [],
        "flags": [],
        "broken_paths": [],
    }


def _add_source(item, kind, path):
    source = {"kind": kind, "path": path}
    if source not in item["sources"]:
        item["sources"].append(source)


def _add_flag(item, flag):
    if flag not in item["flags"]:
        item["flags"].append(flag)


def analyze_library(root, config_root=None, generated=None):
    """只读分析音乐库，返回 `mv-song-index/v1` 报告字典。"""
    root = root or os.path.join(paths.PROJECT, "Assets", "mv", "Music")
    config_root = config_root or paths.CONFIG_ROOT
    report = {
        "schema": "mv-song-index/v1",
        "version": 1,
        "generated": generated or datetime.now().astimezone().isoformat(timespec="seconds"),
        "root": root,
        "config_root": config_root,
        "counts": {"audio": 0, "document": 0, "video": 0, "other": 0, "songs": 0},
        "items": [],
        "problems": [],
    }
    if not os.path.isdir(root):
        report["problems"].append("音乐库目录不存在: %s" % root)
        return report

    all_paths = []
    for cur, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d != ".git"]
        for name in files:
            all_paths.append(os.path.relpath(os.path.join(cur, name), root).replace(os.sep, "/"))
    all_paths.sort()

    config_by_title = {}
    items = {}
    if os.path.isdir(config_root):
        for song_id in sorted(os.listdir(config_root)):
            song_dir = os.path.join(config_root, song_id)
            if (song_id.startswith("_") or song_id == "character_presets"
                    or not os.path.isdir(song_dir)):
                continue
            song_data = _load_json(os.path.join(song_dir, "song.json"))
            style_data = _load_json(os.path.join(song_dir, "suno_style.json"))
            title = song_data.get("title") or song_id
            item = items.setdefault(song_id, _new_item(song_id, title))
            item["config_status"] = "configured"
            for key, value in _config_metadata(style_data).items():
                item["metadata"].setdefault(key, value)
            for key, value in _config_metadata(song_data).items():
                item["metadata"].setdefault(key, value)
            config_by_title[normalize_title(title)] = song_id

    for rel in all_paths:
        kind = classify_file(rel)
        report["counts"][kind] += 1
        if kind == "other" or rel.split("/", 1)[0] in SKIP_SOURCE_DIRS:
            continue
        full = os.path.join(root, rel.replace("/", os.sep))
        text = _read_text(full) if kind == "document" else ""
        title = _extract_title(text, os.path.splitext(os.path.basename(rel))[0]) if text \
            else os.path.splitext(os.path.basename(rel))[0]
        song_id = _song_id_for(title, config_by_title)
        item = items.setdefault(song_id, _new_item(song_id, title))
        _add_source(item, kind, rel)
        if kind == "document":
            item["metadata"].update(extract_metadata(text))

    manifest = _load_json(os.path.join(config_root, "_batch_manifest.json"))
    for entry in manifest.get("songs") or []:
        if not isinstance(entry, dict):
            continue
        title = entry.get("title") or entry.get("song_id") or "unknown"
        song_id = entry.get("song_id") or _song_id_for(title, config_by_title)
        item = items.setdefault(song_id, _new_item(song_id, title))
        if item["config_status"] == "unconfigured":
            item["config_status"] = "configured"
        audio = entry.get("audio_file")
        if not audio:
            continue
        if os.path.isfile(audio):
            rel = os.path.relpath(audio, root).replace(os.sep, "/")
            if not rel.startswith(".."):
                _add_source(item, "audio", rel)
            continue
        candidates = _candidate_paths(audio, all_paths)
        item["config_status"] = "broken_path"
        item["candidate_paths"] = sorted(set(item["candidate_paths"]) | set(candidates))
        item["broken_paths"].append({
            "config_key": "audio_file",
            "original_path": audio,
            "candidate_paths": candidates,
        })

    title_groups = defaultdict(list)
    for song_id, item in items.items():
        if len(item["sources"]) > 1:
            _add_flag(item, "duplicate_candidate")
        title_groups[normalize_title(item["title"])].append(song_id)
        haystack = normalize_title(item["title"] + " " + " ".join(
            source["path"] for source in item["sources"]))
        if any(marker in haystack for marker in RIGHTS_MARKERS):
            _add_flag(item, "rights_review")
        item["sources"].sort(key=lambda s: (s["kind"], s["path"]))
        item["flags"].sort()
    for song_ids in title_groups.values():
        if len(song_ids) > 1:
            for song_id in song_ids:
                _add_flag(items[song_id], "duplicate_candidate")

    report["items"] = [items[key] for key in sorted(items)]
    report["counts"]["songs"] = len(report["items"])
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description="只读分析歌曲库并输出 mv-song-index/v1")
    parser.add_argument("--root", default=os.path.join(paths.PROJECT, "Assets", "mv", "Music"))
    parser.add_argument("--config-root", default=paths.CONFIG_ROOT)
    parser.add_argument("--report", help="报告输出路径（默认 Saved/MV/Log/<日期>/song_library_index.json）")
    args = parser.parse_args(argv)

    report = analyze_library(args.root, args.config_root)
    report_path = args.report or os.path.join(
        paths.PROJECT, "Saved", "MV", "Log",
        datetime.now().strftime("%Y%m%d"), "song_library_index.json")
    os.makedirs(os.path.dirname(os.path.abspath(report_path)), exist_ok=True)
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
        f.write("\n")
    counts = report["counts"]
    print("[SongIndex] %s" % report_path)
    print("[SongIndex] audio=%(audio)d document=%(document)d video=%(video)d "
          "other=%(other)d songs=%(songs)d" % counts)
    return 1 if report["problems"] else 0


if __name__ == "__main__":
    raise SystemExit(main())

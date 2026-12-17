# -*- coding: utf-8 -*-
"""歌曲绑定只读对账器。

模块功能：比较同一首歌在 `outfit_map.json`、`config/character_presets/*.json`、
`config/<song_id>/song.json`、`render.json`、`render_config.py::SONG_MASTER` 与
`layout.json` 中的角色、主序列、舞台引用，输出 `mv-song-bindings/v1` 报告。
只读取来源、不自动改写；已知漂移如实报 `DRIFT`，缺来源报 `MISSING`。
提供 `--selftest-negative` 临时夹具自检，制造冲突后必须从 PASS 翻为 FAIL。
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import sys
import tempfile
import unicodedata
from datetime import datetime

_HERE = os.path.dirname(os.path.abspath(__file__))
_MV = os.path.dirname(os.path.dirname(_HERE))
if _MV not in sys.path:
    sys.path.insert(0, _MV)

from contract import paths  # noqa: E402

SCHEMA = "mv-song-bindings/v1"
CHARACTER_SOURCES = ("outfit_map", "preset", "config_song")
MASTER_SOURCES = ("render_json", "song_master")
STAGE_SOURCES = ("outfit_map", "layout")


def _load_json(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _normalize_key(value):
    text = unicodedata.normalize("NFKC", str(value or "")).strip().casefold()
    return "".join(ch for ch in text if not ch.isspace())


def _source_path(path, mv_root):
    try:
        relative = os.path.relpath(path, mv_root)
        if not relative.startswith(".."):
            return relative.replace(os.sep, "/")
    except ValueError:
        pass
    return str(path).replace(os.sep, "/")


def _source(path, fragment, value, mv_root):
    return {"path": "%s#%s" % (_source_path(path, mv_root), fragment),
            "value": str(value)}


def _normalized_value(field, value):
    text = str(value or "").strip()
    if not text:
        return ""
    leaf = text.rsplit("/", 1)[-1]
    if "." in leaf:
        text = text.rsplit(".", 1)[0]
    if field == "character":
        return text.rstrip("/").split("/")[-1].casefold()
    return text.casefold()


def load_song_master(path):
    """AST 读取 `SONG_MASTER` 字面量表，不执行 render_config.py。"""
    try:
        with open(path, encoding="utf-8-sig") as f:
            tree = ast.parse(f.read(), filename=path)
    except (OSError, SyntaxError, ValueError):
        return {}
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        names = [t.id for t in node.targets if isinstance(t, ast.Name)]
        if "SONG_MASTER" not in names:
            continue
        try:
            value = ast.literal_eval(node.value)
        except (ValueError, TypeError, SyntaxError):
            return {}
        return value if isinstance(value, dict) else {}
    return {}


def _make_item(song_id, title, field, sources, required, present, mv_root):
    missing = [name for name in required if name not in present]
    values = {_normalized_value(field, source["value"]) for source in sources}
    values.discard("")
    if missing:
        verdict = "MISSING"
        detail = "缺少来源: %s" % ", ".join(missing)
    elif len(values) > 1:
        verdict = "DRIFT"
        detail = "来源解析值不一致: %s" % ", ".join(sorted(values))
    else:
        verdict = "MATCH"
        detail = "所有 %d 个来源一致" % len(sources)
    return {"song_id": song_id, "title": title, "field": field,
            "sources": sources, "verdict": verdict, "detail": detail}


def verify_bindings(mv_root=None, config_root=None, contract_root=None,
                    preset_root=None, render_config_path=None, generated=None):
    """只读对账所有可发现歌曲，返回 `mv-song-bindings/v1` 报告。"""
    mv_root = mv_root or paths.MV_SETUP
    config_root = config_root or paths.CONFIG_ROOT
    contract_root = contract_root or os.path.join(mv_root, "contract")
    preset_root = preset_root or os.path.join(mv_root, "asset", "config", "character_presets")
    render_config_path = render_config_path or os.path.join(
        mv_root, "workflow", "s11_render", "render_config.py")

    outfit_path = os.path.join(contract_root, "outfit_map.json")
    outfit = _load_json(outfit_path)
    song_master = load_song_master(render_config_path)

    configs = {}
    title_to_song = {}
    preset_abs = os.path.normcase(os.path.abspath(preset_root))
    if os.path.isdir(config_root):
        for song_id in sorted(os.listdir(config_root)):
            song_dir = os.path.join(config_root, song_id)
            if (not os.path.isdir(song_dir) or song_id.startswith("_")
                    or os.path.normcase(os.path.abspath(song_dir)) == preset_abs):
                continue
            song_data = _load_json(os.path.join(song_dir, "song.json"))
            style_data = _load_json(os.path.join(song_dir, "suno_style.json"))
            title = (song_data.get("title") or style_data.get("title") or song_id)
            configs[song_id] = {
                "title": title,
                "song_path": os.path.join(song_dir, "song.json"),
                "song_data": song_data,
                "render_path": os.path.join(song_dir, "render.json"),
                "render_data": _load_json(os.path.join(song_dir, "render.json")),
                "layout_path": os.path.join(song_dir, "layout.json"),
                "layout_data": _load_json(os.path.join(song_dir, "layout.json")),
            }
            title_to_song[_normalize_key(title)] = song_id
            title_to_song[_normalize_key(song_id)] = song_id

    presets = {}
    if os.path.isdir(preset_root):
        for name in sorted(os.listdir(preset_root)):
            if not name.endswith(".json"):
                continue
            title = name[:-5]
            data = _load_json(os.path.join(preset_root, name))
            preset_id = data.get("preset_id")
            song_id = title_to_song.get(_normalize_key(title))
            if not song_id and preset_id in configs:
                song_id = preset_id
            presets[title] = {
                "path": os.path.join(preset_root, name), "data": data,
                "song_id": song_id or title,
            }

    outfit_rows = {}
    for title, data in outfit.items():
        if not isinstance(data, dict):
            continue
        outfit_rows[title] = {
            "data": data,
            "song_id": title_to_song.get(_normalize_key(title)) or title,
        }

    master_rows = {}
    for title, value in song_master.items():
        master_rows[title] = {
            "value": value,
            "song_id": title_to_song.get(_normalize_key(title)) or title,
        }

    titles_by_id = {}
    for song_id, config in configs.items():
        titles_by_id.setdefault(song_id, config["title"])
    for title, row in outfit_rows.items():
        titles_by_id.setdefault(row["song_id"], title)
    for title, row in presets.items():
        titles_by_id.setdefault(row["song_id"], title)
    for title, row in master_rows.items():
        titles_by_id.setdefault(row["song_id"], title)

    items = []
    for song_id in sorted(titles_by_id):
        title = titles_by_id[song_id]
        outfit_row = outfit_rows.get(title)
        if outfit_row is None:
            for candidate, row in outfit_rows.items():
                if row["song_id"] == song_id:
                    outfit_row, title = row, candidate
                    break
        preset_row = presets.get(title)
        if preset_row is None:
            for candidate, row in presets.items():
                if row["song_id"] == song_id:
                    preset_row = row
                    break
        master_row = master_rows.get(title)
        if master_row is None:
            for candidate, row in master_rows.items():
                if row["song_id"] == song_id:
                    master_row = row
                    break
        config = configs.get(song_id)

        character_sources, character_present = [], set()
        if outfit_row and outfit_row["data"].get("char_mesh"):
            value = outfit_row["data"]["char_mesh"]
            character_sources.append(_source(outfit_path, "%s.char_mesh" % title,
                                             value, mv_root))
            character_present.add("outfit_map")
            label = outfit_row["data"].get("actor_label")
            if label:
                character_sources.append(_source(outfit_path, "%s.actor_label" % title,
                                                 label, mv_root))
        if preset_row and preset_row["data"].get("base_asset"):
            character_sources.append(
                _source(preset_row["path"], "base_asset",
                        preset_row["data"]["base_asset"], mv_root))
            character_present.add("preset")
        if config:
            for index, actor in enumerate(config["song_data"].get("characters") or []):
                if not isinstance(actor, dict):
                    continue
                if actor.get("model"):
                    character_sources.append(
                        _source(config["song_path"], "characters[%d].model" % index,
                                actor["model"], mv_root))
                    character_present.add("config_song")
                if actor.get("label"):
                    character_sources.append(
                        _source(config["song_path"], "characters[%d].label" % index,
                                actor["label"], mv_root))
        items.append(_make_item(song_id, title, "character", character_sources,
                                CHARACTER_SOURCES, character_present, mv_root))

        master_sources, master_present = [], set()
        if config and config["render_data"].get("master_seq"):
            master_sources.append(
                _source(config["render_path"], "master_seq",
                        config["render_data"]["master_seq"], mv_root))
            master_present.add("render_json")
        if master_row and master_row["value"]:
            master_sources.append(
                _source(render_config_path, "SONG_MASTER[%s]" % title,
                        master_row["value"], mv_root))
            master_present.add("song_master")
        items.append(_make_item(song_id, title, "master_sequence", master_sources,
                                MASTER_SOURCES, master_present, mv_root))

        stage_sources, stage_present = [], set()
        if outfit_row and outfit_row["data"].get("stage_map"):
            stage_sources.append(_source(outfit_path, "%s.stage_map" % title,
                                         outfit_row["data"]["stage_map"], mv_root))
            stage_present.add("outfit_map")
        if config and config["layout_data"].get("stage_map_path"):
            stage_sources.append(
                _source(config["layout_path"], "stage_map_path",
                        config["layout_data"]["stage_map_path"], mv_root))
            stage_present.add("layout")
        items.append(_make_item(song_id, title, "stage_map", stage_sources,
                                STAGE_SOURCES, stage_present, mv_root))

    counts = {"MATCH": 0, "DRIFT": 0, "MISSING": 0}
    for item in items:
        counts[item["verdict"]] += 1
    return {
        "schema": SCHEMA,
        "version": 1,
        "generated": generated or datetime.now().astimezone().isoformat(timespec="seconds"),
        "items": items,
        "counts": counts,
        "verdict": "FAIL" if counts["DRIFT"] or counts["MISSING"] else "PASS",
    }


def negative_selftest():
    """临时夹具制造 preset 冲突，验证报告从 PASS 翻为 FAIL。"""
    with tempfile.TemporaryDirectory(prefix="mv_binding_selftest_") as tmp:
        mv_root = os.path.join(tmp, "Scripts", "MV")
        config_root = os.path.join(mv_root, "config")
        contract_root = os.path.join(mv_root, "contract")
        preset_root = os.path.join(mv_root, "config", "character_presets")
        render_dir = os.path.join(mv_root, "workflow", "s11_render")
        render_path = os.path.join(render_dir, "render_config.py")
        for directory in (config_root, contract_root, preset_root, render_dir):
            os.makedirs(directory, exist_ok=True)
        song_dir = os.path.join(config_root, "demo")
        os.makedirs(song_dir, exist_ok=True)

        def write(path, data):
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False)

        write(os.path.join(song_dir, "song.json"),
              {"song_id": "demo", "title": "演示曲",
               "characters": [{"model": "/Game/A", "label": "A"}]})
        write(os.path.join(song_dir, "render.json"), {"master_seq": "/Game/Seq/A"})
        write(os.path.join(song_dir, "layout.json"), {"stage_map_path": "/Game/Maps/A"})
        write(os.path.join(contract_root, "outfit_map.json"),
              {"演示曲": {"char_mesh": "/Game/A", "actor_label": "A",
                      "stage_map": "/Game/Maps/A"}})
        write(os.path.join(preset_root, "演示曲.json"),
              {"base_asset": "/Game/B", "preset_id": "demo"})
        with open(render_path, "w", encoding="utf-8") as f:
            f.write('SONG_MASTER = {"演示曲": "/Game/Seq/A"}\n')
        return verify_bindings(mv_root=mv_root, config_root=config_root,
                               contract_root=contract_root, preset_root=preset_root,
                               render_config_path=render_path)


def main(argv=None):
    parser = argparse.ArgumentParser(description="只读对账歌曲角色/主序列/舞台绑定")
    parser.add_argument("--mv-root", default=paths.MV_SETUP)
    parser.add_argument("--config-root", default=paths.CONFIG_ROOT)
    parser.add_argument("--report", help="报告输出路径（默认 Saved/MV/Log/<日期>/song_binding_drift.json）")
    parser.add_argument("--selftest-negative", action="store_true",
                        help="临时夹具制造冲突，验证 FAIL；不写来源文件")
    args = parser.parse_args(argv)

    if args.selftest_negative:
        result = negative_selftest()
        print("[BindingSelftest] verdict=%s DRIFT=%d"
              % (result["verdict"], result["counts"]["DRIFT"]))
        return 0 if result["verdict"] == "FAIL" and result["counts"]["DRIFT"] else 1

    report = verify_bindings(mv_root=args.mv_root, config_root=args.config_root)
    report_path = args.report or os.path.join(
        paths.PROJECT, "Saved", "MV", "Log",
        datetime.now().strftime("%Y%m%d"), "song_binding_drift.json")
    os.makedirs(os.path.dirname(os.path.abspath(report_path)), exist_ok=True)
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print("[Binding] %s" % report_path)
    print("[Binding] verdict=%(verdict)s counts=%(counts)s" % report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

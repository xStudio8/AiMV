# -*- coding: utf-8 -*-
"""短剧资产索引与匹配（UE 资产路径 / 概念设计图）。

模块功能：把 UE 扫描结果（`scan_content_ue.py` 的 JSON）建成可查询目录，
按场景/角色标签给每个镜头挑候选资产；duckdb 只是可选加速层，缺失时
自动落 JSON（`<db>.json`），保证无 duckdb 的机器也能跑通离线链路。
"""
from __future__ import annotations

import argparse
import importlib
import json
import os
import re
import sys

SCAN_SCHEMA = "drama-asset-catalog/v1"
_TAG_SPLIT_RE = re.compile(r"[\s,;/、|]+")

_DEFAULT_WEIGHTS = {"type": 1.0, "era": 1.0, "archetype": 2.0,
                    "mood": 1.5, "name": 3.0}
_MV_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_DEFAULT_DB = os.path.join(_MV_ROOT, "asset", "drama_assets.duckdb")


def _tag_set(item):
    tags = item.get("tags") or []
    if isinstance(tags, dict):
        tags = list(tags.keys())
    if isinstance(tags, str):
        tags = [tags]
    result = set()
    for tag in tags:
        if not isinstance(tag, str):
            continue
        for part in _TAG_SPLIT_RE.split(tag.strip()):
            if part:
                result.add(part)
    return result


def score(item, req, weights=None):
    """标签命中打分；0 表示没有可用信号。"""
    weights = weights or _DEFAULT_WEIGHTS
    tags = _tag_set(item)
    archetype = str(item.get("archetype") or "")
    name = str(item.get("name") or "")
    total = 0.0
    for key, weight in weights.items():
        if key == "type":
            if item.get("type") == req.get("type"):
                total += weight
            continue
        wanted = req.get(key)
        if wanted is None or wanted == "":
            continue
        wanted = str(wanted)
        if wanted in tags:
            total += weight
        elif key == "name" and wanted in name:
            total += weight
        elif key == "archetype" and wanted in archetype:
            total += weight
    return total


class Catalog:
    def __init__(self, rows):
        self.rows = list(rows)

    def __len__(self):
        return len(self.rows)

    @staticmethod
    def from_raw_json(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        if isinstance(data, list):
            rows = data
        elif isinstance(data, dict):
            rows = data.get("rows") or data.get("assets") or []
        else:
            raise ValueError("资产扫描 JSON 根节点必须是数组或对象: %s" % path)
        normalized = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            asset_id = row.get("asset_id") or row.get("id")
            if not asset_id:
                continue
            item = dict(row)
            item["asset_id"] = str(asset_id)
            item.setdefault("path", str(asset_id).split(".")[0])
            normalized.append(item)
        if not normalized:
            raise ValueError("资产扫描结果里没有带 asset_id/id 的条目: %s" % path)
        return Catalog(normalized)

    @staticmethod
    def from_json(path):
        return Catalog.from_raw_json(path)

    @staticmethod
    def from_duckdb(path):
        try:
            duckdb = importlib.import_module("duckdb")
        except ImportError as exc:
            raise RuntimeError(
                "duckdb 未安装，可改用 %s.json（build 会自动生成）" % path) from exc
        con = duckdb.connect(path, read_only=True)
        try:
            columns = [row[0] for row in con.execute(
                "DESCRIBE asset_catalog").fetchall()]
            data = con.execute("SELECT * FROM asset_catalog").fetchall()
        finally:
            con.close()
        rows = [dict(zip(columns, values)) for values in data]
        for row in rows:
            tags = row.get("tags")
            if isinstance(tags, str):
                try:
                    row["tags"] = json.loads(tags)
                except json.JSONDecodeError:
                    row["tags"] = tags
        return Catalog(rows)

    def match(self, req, top=3, weights=None):
        candidates = self.rows
        if req.get("type"):
            candidates = [row for row in self.rows
                          if row.get("type") == req["type"]]
        scored = [(score(row, req, weights), row) for row in candidates]
        positive = [pair for pair in scored if pair[0] > 0]
        ranked = sorted(positive or scored,
                        key=lambda pair: (-pair[0], str(pair[1].get("asset_id"))))
        results = []
        for value, row in ranked[:max(1, int(top))]:
            results.append({
                "asset_id": row.get("asset_id", ""),
                "path": row.get("path", ""),
                "type": row.get("type", ""),
                "score": round(value, 3),
                "tags": sorted(_tag_set(row)),
            })
        return results

    def build_duckdb(self, path):
        try:
            duckdb = importlib.import_module("duckdb")
        except ImportError:
            return False
        con = duckdb.connect(path)
        try:
            con.execute("DROP TABLE IF EXISTS asset_catalog")
            con.execute(
                "CREATE TABLE asset_catalog (asset_id VARCHAR, path VARCHAR, "
                "type VARCHAR, archetype VARCHAR, tags VARCHAR, source VARCHAR)")
            con.executemany(
                "INSERT INTO asset_catalog VALUES (?, ?, ?, ?, ?, ?)",
                [(row.get("asset_id", ""), row.get("path", ""),
                  row.get("type", ""), row.get("archetype", ""),
                  json.dumps(sorted(_tag_set(row)), ensure_ascii=False),
                  row.get("source", "")) for row in self.rows])
        finally:
            con.close()
        return True

    def dump_json(self, path):
        parent = os.path.dirname(os.path.abspath(path))
        os.makedirs(parent, exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump({"schema": SCAN_SCHEMA, "rows": self.rows}, handle,
                      ensure_ascii=False, indent=2)
        os.replace(tmp, path)


def build_catalog(raw_path, db_path):
    """建目录并返回实际可读路径：duckdb 可用返回 db_path，否则返回 <db>.json。"""
    catalog = Catalog.from_raw_json(raw_path)
    json_path = db_path if db_path.lower().endswith(".json") else db_path + ".json"
    catalog.dump_json(json_path)
    if db_path.lower().endswith(".json"):
        return json_path
    try:
        built = catalog.build_duckdb(db_path)
    except Exception as exc:  # duckdb 存在但建库失败时也退回 JSON，避免整链中断
        print("[CATALOG] WARN duckdb 建库失败，使用 JSON: %s" % exc)
        built = False
    return db_path if built else json_path


def open_catalog(db_path, raw_path=None):
    if db_path.lower().endswith(".json") and os.path.isfile(db_path):
        return Catalog.from_json(db_path)
    if os.path.isfile(db_path):
        try:
            return Catalog.from_duckdb(db_path)
        except RuntimeError:
            pass
    json_path = db_path if db_path.lower().endswith(".json") else db_path + ".json"
    if os.path.isfile(json_path):
        return Catalog.from_json(json_path)
    if raw_path:
        return Catalog.from_raw_json(raw_path)
    raise FileNotFoundError("找不到资产目录: %s（或 %s）" % (db_path, json_path))


def match_script(script, catalog, top=3):
    """按镜头给 scene + characters 挑候选；scene 无命中时退回任意场景。"""
    data = script.to_dict() if hasattr(script, "to_dict") else script
    shots = data.get("shots") if isinstance(data, dict) else None
    if not isinstance(shots, list):
        raise ValueError("drama sections 缺少 shots 数组")
    result = {}
    for shot in shots:
        if not isinstance(shot, dict) or not shot.get("shot_id"):
            continue
        shot_id = shot["shot_id"]
        mood = shot.get("mood", "")
        location = shot.get("location", "")
        scene_req = {"type": "scene"}
        if mood:
            scene_req["mood"] = mood
        if location:
            scene_req["name"] = location
        scenes = catalog.match(scene_req, top=top)
        if not scenes:
            scenes = catalog.match({"type": "scene"}, top=top)
        characters = []
        for name in shot.get("characters") or []:
            if not isinstance(name, str) or not name.strip():
                continue
            req = {"type": "character", "archetype": name}
            if mood:
                req["mood"] = mood
            candidates = catalog.match(req, top=1)
            if not candidates:
                candidates = catalog.match({"type": "character"}, top=1)
            if candidates:
                characters.append({"name": name,
                                   "asset_id": candidates[0]["asset_id"],
                                   "path": candidates[0].get("path", "")})
        entry = {}
        if scenes:
            entry["scene"] = {"asset_id": scenes[0]["asset_id"],
                              "path": scenes[0].get("path", ""),
                              "score": scenes[0]["score"]}
        if characters:
            entry["characters"] = characters
        result[shot_id] = entry
    return {"schema": SCAN_SCHEMA, "shots": result}


def _cmd_build(args):
    path = build_catalog(args.raw, args.db)
    print("[CATALOG] %d rows -> %s" % (len(Catalog.from_raw_json(args.raw)), path))
    return 0


def _cmd_match(args):
    catalog = open_catalog(args.db, args.raw)
    req = {"type": args.asset_type, "archetype": args.archetype,
           "era": args.era, "mood": args.mood, "name": args.name}
    print(json.dumps(catalog.match(req, top=args.top),
                     ensure_ascii=False, indent=2))
    return 0


def _cmd_match_script(args):
    with open(args.sections, encoding="utf-8") as handle:
        script = json.load(handle)
    catalog = open_catalog(args.db, args.raw)
    result = match_script(script, catalog, top=args.top)
    parent = os.path.dirname(os.path.abspath(args.out))
    os.makedirs(parent, exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as handle:
        json.dump(result, handle, ensure_ascii=False, indent=2)
    print("[MATCH] %d shots -> %s" % (len(result["shots"]), args.out))
    return 0


def main():
    parser = argparse.ArgumentParser(description="短剧资产目录/匹配")
    sub = parser.add_subparsers(dest="cmd", required=True)

    build = sub.add_parser("build")
    build.add_argument("--raw", required=True)
    build.add_argument("--db", default=_DEFAULT_DB)
    build.set_defaults(func=_cmd_build)

    match = sub.add_parser("match")
    match.add_argument("--db", default=_DEFAULT_DB)
    match.add_argument("--raw", default="")
    match.add_argument("--type", dest="asset_type", default="")
    match.add_argument("--archetype", default="")
    match.add_argument("--era", default="")
    match.add_argument("--mood", default="")
    match.add_argument("--name", default="")
    match.add_argument("--top", type=int, default=5)
    match.set_defaults(func=_cmd_match)

    ms = sub.add_parser("match-script")
    ms.add_argument("--sections", required=True)
    ms.add_argument("--db", default=_DEFAULT_DB)
    ms.add_argument("--raw", default="")
    ms.add_argument("--out", required=True)
    ms.add_argument("--top", type=int, default=3)
    ms.set_defaults(func=_cmd_match_script)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())

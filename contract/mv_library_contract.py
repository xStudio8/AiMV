"""MV 资产库契约层（Docs/AI动画工作流-UE.md 第三部分）。

统一标签词表（mv_tag_dictionary.csv）+ 资产目录（mv_library.csv）的加载与校验。
纯 Python，不 import unreal / bpy；默认 CSV 路径相对本文件解析，可被参数覆盖。

日志如需落盘统一走 Scripts/MV/mv_log.py（本模块默认只返回错误列表，不落盘）。
"""

from __future__ import annotations

import csv
import os
from typing import Dict, List, Optional, Set

_TAG_DICT_FILE = "mv_tag_dictionary.csv"
_LIBRARY_FILE = "mv_library.csv"

#: 资产类别白名单（character/dance/stage/camera/fx/pp/light）
CATEGORIES: Set[str] = {
    "character", "dance", "stage", "camera", "fx", "pp", "light",
}

#: 舞蹈类资产的必填字段
DANCE_REQUIRED_FIELDS = ("native_bpm", "beats_length")

#: 合法路径前缀（虚构库目录，须以 /Game/ 开头）
PATH_PREFIX = "/Game/"


def _default_path(filename: str, csv_path: Optional[str] = None) -> str:
    """默认路径相对本文件解析；显式传入 csv_path 时直接使用。"""
    if csv_path is not None:
        return csv_path
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), filename)


def load_tag_dictionary(csv_path: Optional[str] = None) -> Dict[str, Set[str]]:
    """加载统一标签词表 → {dimension: {合法值...}}。"""
    path = _default_path(_TAG_DICT_FILE, csv_path)
    table: Dict[str, Set[str]] = {}
    with open(path, "r", encoding="utf-8-sig", newline="") as fh:
        for row in csv.DictReader(fh):
            dim = (row.get("dimension") or "").strip()
            val = (row.get("value") or "").strip()
            if not dim or not val:
                continue
            table.setdefault(dim, set()).add(val)
    return table


def _parse_tags(raw: str) -> Dict[str, str]:
    """解析 'dim:val;dim:val' 形式的标签串 → dict[str, str]。"""
    tags: Dict[str, str] = {}
    for pair in raw.split(";"):
        pair = pair.strip()
        if not pair:
            continue
        if ":" not in pair:
            tags[pair] = ""
            continue
        dim, val = pair.split(":", 1)
        tags[dim.strip()] = val.strip()
    return tags


def load_library(csv_path: Optional[str] = None) -> List[dict]:
    """加载资产目录。

    每行：tags 解析为 dict[str, str]（energy 额外转 int）；
    native_bpm / beats_length 转 int 或 None；loopable 转 bool。
    """
    path = _default_path(_LIBRARY_FILE, csv_path)
    rows: List[dict] = []
    with open(path, "r", encoding="utf-8-sig", newline="") as fh:
        for raw in csv.DictReader(fh):
            row = {k: (v or "").strip() for k, v in raw.items()}
            parsed = dict(row)
            parsed["tags"] = _parse_tags(row.get("tags", ""))
            for field in ("native_bpm", "beats_length"):
                try:
                    parsed[field] = int(row.get(field, ""))
                except (TypeError, ValueError):
                    parsed[field] = None
            parsed["loopable"] = row.get("loopable", "").strip().lower() == "true"
            try:
                parsed["duration_sec"] = float(row["duration_sec"])
            except (KeyError, ValueError):
                parsed["duration_sec"] = None
            # energy 标签转 int
            if isinstance(parsed["tags"].get("energy"), str):
                try:
                    parsed["tags"]["energy"] = int(parsed["tags"]["energy"])
                except ValueError:
                    pass
            rows.append(parsed)
    return rows


def validate_library(rows: List[dict], tag_dict: Dict[str, Set[str]]) -> List[str]:
    """校验资产目录，返回错误列表（空列表 = 通过）。"""
    errors: List[str] = []
    energy_values = tag_dict.get("energy", set())

    for idx, row in enumerate(rows, start=1):
        asset_id = row.get("asset_id") or f"row{idx}"
        where = f"[{asset_id}]"

        # category 合法性
        category = row.get("category", "")
        if category not in CATEGORIES:
            errors.append(f"{where} 非法 category: {category!r}")
            continue

        # path 合法性
        path = row.get("path", "")
        if not path.startswith(PATH_PREFIX):
            errors.append(f"{where} 非法 path（须以 {PATH_PREFIX} 开头）: {path!r}")

        # 标签校验：未知维度 / 未知取值
        tags = row.get("tags") or {}
        if isinstance(tags, str):
            tags = _parse_tags(tags)  # 兼容传入未解析的 CSV 原始行
            row["tags"] = tags
        if not isinstance(tags, dict):
            errors.append(f"{where} tags 未解析为 dict")
            continue
        for dim, val in tags.items():
            if dim not in tag_dict:
                errors.append(f"{where} 未知标签维度: {dim!r}")
                continue
            if str(val) not in tag_dict[dim]:
                errors.append(f"{where} 未知标签值: {dim}:{val}")

        # 舞蹈必填字段
        if category == "dance":
            for field in DANCE_REQUIRED_FIELDS:
                if row.get(field) in (None, "",):
                    errors.append(f"{where} 舞蹈资产缺少必填字段 {field}")
            # energy 为 int 时也查一遍合法值
            energy = tags.get("energy")
            if isinstance(energy, int) and str(energy) not in energy_values:
                errors.append(f"{where} 未知标签值: energy:{energy}")

    return errors


def load_and_validate(
    library_csv: Optional[str] = None,
    tag_dict_csv: Optional[str] = None,
) -> List[str]:
    """便捷入口：加载词表 + 目录并校验，返回错误列表。"""
    tag_dict = load_tag_dictionary(tag_dict_csv)
    rows = load_library(library_csv)
    return validate_library(rows, tag_dict)


def _selftest() -> int:
    """python Scripts/MV/contract/mv_library_contract.py 直接自检。"""
    tag_dict = load_tag_dictionary()
    rows = load_library()
    errors = validate_library(rows, tag_dict)
    print(f"tag dictionary: {len(tag_dict)} dimensions")
    for dim, vals in sorted(tag_dict.items()):
        print(f"  {dim}: {len(vals)} values")
    print(f"library rows: {len(rows)}")
    if errors:
        print("FAIL:")
        for e in errors:
            print(f"  - {e}")
        return 1
    print("PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(_selftest())

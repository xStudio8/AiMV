# -*- coding: utf-8 -*-
"""MV 角色预设契约：CharacterPreset 数据结构、校验与读写。

模块功能：定义歌曲 → 角色预设（模型/捏脸/换装/材质/槽位）的唯一格式，并提供校验。
本模块是纯数据层：不 import unreal、不 import bpy、不启动任何进程。
"""
import json
import os
from dataclasses import asdict, dataclass, field, replace

SCHEMA_VERSION = 1

_SOURCES = ("mutable", "metahuman", "cc5", "xcc")
_HEX = "0123456789abcdefABCDEF"


class PresetError(Exception):
    """角色预设不完整或不合法。"""


@dataclass(frozen=True)
class CharacterPreset:
    """一支歌曲绑定的角色预设（一次 MV 一个角色）。"""

    preset_id: str
    version: int
    source: str
    base_asset: str
    face: dict = field(default_factory=dict)
    body: dict = field(default_factory=dict)
    outfit: dict = field(default_factory=dict)
    groom: tuple = field(default_factory=tuple)
    materials: tuple = field(default_factory=tuple)
    slots: tuple = field(default_factory=tuple)
    provenance: dict = field(default_factory=dict)
    preset_sha256: str = ""

    def with_version(self, v):
        """返回版本号替换为 v 的新预设（原对象不变）。"""
        return replace(self, version=v)


def validate_character_preset(p):
    """返回问题列表；空列表表示可以交给下游使用。"""
    problems = []
    if not p.preset_id:
        problems.append("preset_id 为空")
    if int(p.version) != SCHEMA_VERSION:
        problems.append("version=%s（期望 %d）" % (p.version, SCHEMA_VERSION))
    if p.source not in _SOURCES:
        problems.append("source=%s（期望 %s）" % (p.source, "/".join(_SOURCES)))
    if not p.base_asset:
        problems.append("base_asset 为空")
    sha = p.preset_sha256
    if sha and not (len(sha) == 64 and all(c in _HEX for c in sha)):
        problems.append("preset_sha256 非法（应为空或 64 位十六进制）")
    return problems


def preset_dict(p):
    """CharacterPreset → 可写入 preset.json 的 dict。"""
    d = asdict(p)
    d["version"] = int(p.version)
    d["groom"] = list(p.groom)
    d["materials"] = list(p.materials)
    d["slots"] = list(p.slots)
    return d


def write_character_preset(p, path):
    problems = validate_character_preset(p)
    if problems:
        raise PresetError("; ".join(problems))
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(preset_dict(p), f, ensure_ascii=False, indent=2, sort_keys=True)
    return path


def load_character_preset(path):
    """读取并校验 preset.json，返回 CharacterPreset；不合法抛 PresetError。"""
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    p = CharacterPreset(
        preset_id=data.get("preset_id", ""),
        version=int(data.get("version", 0)),
        source=data.get("source", ""),
        base_asset=data.get("base_asset", ""),
        face=dict(data.get("face") or {}),
        body=dict(data.get("body") or {}),
        outfit=dict(data.get("outfit") or {}),
        groom=tuple(data.get("groom") or ()),
        materials=tuple(data.get("materials") or ()),
        slots=tuple(data.get("slots") or ()),
        provenance=dict(data.get("provenance") or {}),
        preset_sha256=data.get("preset_sha256", ""),
    )
    problems = validate_character_preset(p)
    if problems:
        raise PresetError("%s: %s" % (path, "; ".join(problems)))
    return p

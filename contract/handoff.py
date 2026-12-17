# -*- coding: utf-8 -*-
"""MV Blender→UE 交付契约：handoff 数据结构、校验与读写。

模块功能：定义 Blender 侧产出的 manifest.json 的唯一格式，并提供校验。
本模块是纯数据层：不 import unreal、不 import bpy、不启动任何进程。
"""
import json
import os
from dataclasses import asdict, dataclass, field, replace

MANIFEST_VERSION = 1
META_REQUIRED_KEYS = ("exporter", "exported_at", "fingerprint")


class ManifestError(Exception):
    """handoff 清单不完整或不合法。"""


@dataclass(frozen=True)
class HandoffModel:
    """Blender 交付给 UE 的全部内容（一次 MV 一支动作）。"""

    mesh_asset: str
    mesh_fbx: str
    skeleton_asset: object          # str | None: None 表示自建骨架
    skeleton_name: str
    anim_fbx_by_id: dict = field(default_factory=dict)
    textures: tuple = ()
    morph_import: bool = False
    manifest_version: int = MANIFEST_VERSION
    meta_sidecar: str = ""          # 同目录 *.meta.json 路径；空表示未提供


def validate_meta_sidecar(path):
    """校验 meta sidecar；返回问题列表，空列表表示可用。"""
    if not path:
        return []
    if not os.path.isfile(path):
        return ["meta sidecar 不存在: %s" % path]
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except Exception as exc:
        return ["meta sidecar JSON 无效: %s (%s)" % (path, exc)]
    if not isinstance(data, dict):
        return ["meta sidecar 必须是 JSON 对象: %s" % path]
    missing = [k for k in META_REQUIRED_KEYS if not data.get(k)]
    if missing:
        return ["meta sidecar 缺少字段: %s" % ", ".join(missing)]
    return []


def validate_handoff(h):
    """返回问题列表；空列表表示可以交给 UE。"""
    problems = []
    if not h.mesh_asset:
        problems.append("mesh_asset 为空")
    if int(h.manifest_version) != MANIFEST_VERSION:
        problems.append("manifest_version=%s（期望 %d）"
                        % (h.manifest_version, MANIFEST_VERSION))
    if h.skeleton_name and not h.skeleton_asset:
        problems.append("skeleton_name=%s 但 skeleton_asset 为空" % h.skeleton_name)
    if h.morph_import:
        if not h.skeleton_asset:
            problems.append("morph_import=True 但没有 skeleton_asset")
        if not any(str(n).endswith("_morphs") for n in h.anim_fbx_by_id):
            problems.append("morph_import=True 但 anim_fbx_by_id 里没有 *_morphs 动作")
    for tex in h.textures:
        if not os.path.exists(tex):
            problems.append("贴图不存在: %s" % tex)
    problems.extend(validate_meta_sidecar(h.meta_sidecar))
    return problems


def manifest_dict(h):
    """HandoffModel → 可写入 manifest.json 的 dict。"""
    d = asdict(h)
    d["manifest_version"] = int(h.manifest_version)
    d["textures"] = list(h.textures)
    d["meta_sidecar"] = h.meta_sidecar or ""
    return d


def write_manifest(h, path):
    problems = validate_handoff(h)
    if problems:
        raise ManifestError("; ".join(problems))
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(manifest_dict(h), f, ensure_ascii=False, indent=2)
    return path


def load_manifest(path):
    """读取并校验 manifest.json，返回 HandoffModel；不合法抛 ManifestError。"""
    from contract.paths import resolve

    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    h = HandoffModel(
        mesh_asset=data.get("mesh_asset", ""),
        mesh_fbx=data.get("mesh_fbx", ""),
        skeleton_asset=data.get("skeleton_asset"),
        skeleton_name=data.get("skeleton_name", ""),
        anim_fbx_by_id=dict(data.get("anim_fbx_by_id") or {}),
        textures=tuple(data.get("textures") or ()),
        morph_import=bool(data.get("morph_import", False)),
        manifest_version=int(data.get("manifest_version", 0)),
        meta_sidecar=data.get("meta_sidecar") or "",
    )
    # 配置统一存相对路径（相对工程根）；这里统一解析为绝对路径供 UE 消费。
    # HandoffModel 是 frozen dataclass：用 replace 生成新实例，不就地赋值。
    h = replace(
        h,
        mesh_fbx=resolve(h.mesh_fbx),
        anim_fbx_by_id={k: resolve(v) for k, v in h.anim_fbx_by_id.items()},
        textures=tuple(resolve(t) for t in h.textures),
        meta_sidecar=resolve(h.meta_sidecar),
    )
    problems = validate_handoff(h)
    if problems:
        raise ManifestError("%s: %s" % (path, "; ".join(problems)))
    return h

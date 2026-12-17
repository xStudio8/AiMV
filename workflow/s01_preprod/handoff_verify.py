# -*- coding: utf-8 -*-
"""Handoff manifest v1 命令行校验器。

模块功能：读取 manifest.json，按 handoff-manifest v1 校验字段与资产路径，
输出字段级错误和 meta sidecar 状态。旧 UE FirstSound 场景检查脚本已归档到
Scripts/MV/legacy/ue_pre_separation/qa_handoff_verify.scene_check.py。
"""
import argparse
import json
import os
import sys

_MV = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _MV not in sys.path:
    sys.path.insert(0, _MV)

from contract.handoff import (  # noqa: E402
    MANIFEST_VERSION, HandoffModel, validate_handoff, validate_meta_sidecar,
)
from contract.paths import resolve as _resolve  # noqa: E402


def _dedupe(items):
    return list(dict.fromkeys(items))


def _check_file_path(label, path, errors):
    if not path:
        errors.append("%s: 路径为空" % label)
        return
    if not os.path.isabs(path):
        errors.append("%s: 必须是绝对路径，实际=%s" % (label, path))
        return
    if not os.path.exists(path):
        errors.append("%s: 文件不存在: %s" % (label, path))


def _check_unreal_path(label, path, errors):
    if not path:
        errors.append("%s: 不能为空（必须以 /Game/ 开头）" % label)
    elif not str(path).startswith("/Game/"):
        errors.append("%s: 必须以 /Game/ 开头，实际=%s" % (label, path))


def _load_payload(path):
    """返回 (data, errors)。JSON 结构错误也必须给出字段级提示。"""
    if not os.path.isfile(path):
        return {}, ["manifest: 文件不存在: %s" % path]
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except Exception as exc:
        return {}, ["manifest: JSON 解析失败: %s (%s)" % (path, exc)]
    if not isinstance(data, dict):
        return {}, ["manifest: 顶层必须是 JSON 对象"]
    return data, []


def _validate(data, manifest_path):
    """返回 (HandoffModel, errors, meta_status)。"""
    errors = []
    version_raw = data.get("manifest_version", 0)
    try:
        version = int(version_raw)
    except (TypeError, ValueError):
        version = 0
    if version != MANIFEST_VERSION:
        errors.append("manifest_version=%r（期望 %d）"
                      % (version_raw, MANIFEST_VERSION))

    _check_unreal_path("mesh_asset", data.get("mesh_asset", ""), errors)
    _check_unreal_path("skeleton_asset", data.get("skeleton_asset"), errors)
    if not data.get("skeleton_name"):
        errors.append("skeleton_name: 不能为空")

    raw_anims = data.get("anim_fbx_by_id") or {}
    if not isinstance(raw_anims, dict):
        errors.append("anim_fbx_by_id: 必须是 JSON 对象")
        raw_anims = {}
    raw_textures = data.get("textures") or []
    if not isinstance(raw_textures, list):
        errors.append("textures: 必须是 JSON 数组")
        raw_textures = []
    meta_sidecar = data.get("meta_sidecar") or ""

    # manifest 按契约存相对路径（相对工程根）；与 load_manifest 同口径解析为绝对路径后校验。
    # 这样 CLI 门禁在任意 cwd 下都对绝对路径做判定，而非误报"必须是绝对路径"。
    h = HandoffModel(
        mesh_asset=data.get("mesh_asset", ""),
        mesh_fbx=_resolve(data.get("mesh_fbx", "")),
        skeleton_asset=data.get("skeleton_asset"),
        skeleton_name=data.get("skeleton_name", ""),
        anim_fbx_by_id={k: _resolve(v) for k, v in raw_anims.items()},
        textures=tuple(_resolve(t) for t in raw_textures),
        morph_import=bool(data.get("morph_import", False)),
        manifest_version=version,
        meta_sidecar=_resolve(meta_sidecar),
    )

    errors.extend(validate_handoff(h))
    _check_file_path("mesh_fbx", h.mesh_fbx, errors)
    for action_id, fbx in h.anim_fbx_by_id.items():
        _check_file_path("anim_fbx_by_id[%s]" % action_id, fbx, errors)
    for idx, tex in enumerate(h.textures):
        _check_file_path("textures[%d]" % idx, tex, errors)

    meta_problems = validate_meta_sidecar(h.meta_sidecar)
    if meta_problems:
        for problem in meta_problems:
            errors.append("meta_sidecar: %s" % problem)
        meta_status = "FAIL"
    elif h.meta_sidecar:
        meta_status = "PASS"
    else:
        meta_status = "SKIP (v1 允许缺失)"

    # load_manifest 的公共错误与 CLI 的字段级错误会重叠，保留首次出现顺序。
    errors = _dedupe(errors)
    return h, errors, meta_status


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Validate a handoff manifest v1 and report field-level errors")
    parser.add_argument("manifest", help="path to handoff manifest.json")
    args = parser.parse_args(argv)

    path = os.path.abspath(args.manifest)
    data, errors = _load_payload(path)
    print("[HANDOFF] manifest=%s" % path)
    if errors:
        for err in errors:
            print("[FAIL] %s" % err)
        return 1

    h, errors, meta_status = _validate(data, path)
    if errors:
        print("[HANDOFF] FAIL %d error(s)" % len(errors))
        for err in errors:
            print("[FAIL] %s" % err)
        return 1

    print("[HANDOFF] PASS")
    print("  manifest_version=%d" % h.manifest_version)
    print("  animations=%d" % len(h.anim_fbx_by_id))
    print("  textures=%d" % len(h.textures))
    print("  meta_sidecar=%s (%s)" % (h.meta_sidecar or "<missing>", meta_status))
    return 0


if __name__ == "__main__":
    sys.exit(main())

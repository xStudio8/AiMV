# -*- coding: utf-8 -*-
"""Blender → UE handoff 写出：收集导出结果并落 manifest.json 与 meta sidecar。

模块功能：把 Blender 导出的 FBX/贴图路径收成一个经过校验的 manifest，
同时写出可追溯的 `*.meta.json`。重复导出时先把旧清单复制成明确标记的
historical 副本，不删除任何文件。本模块不 import bpy。
"""
import hashlib
import json
import os
from dataclasses import replace
from datetime import datetime, timezone

from contract.handoff import HandoffModel, ManifestError, validate_handoff, write_manifest


def _utc_now():
    return datetime.now(timezone.utc).isoformat()


def _meta_path_for(path):
    base = path[:-5] if path.lower().endswith(".json") else path
    return base + ".meta.json"


def _write_json(path, data):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def _fingerprint(h):
    """由清单字段和产物文件状态生成指纹；不依赖 Blender 运行时。"""
    parts = [h.mesh_asset, h.mesh_fbx, str(h.skeleton_asset or ""),
             h.skeleton_name, str(bool(h.morph_import))]
    for action_id in sorted(h.anim_fbx_by_id, key=str):
        parts.append("anim:%s=%s" % (action_id, h.anim_fbx_by_id[action_id]))
    for tex in sorted(h.textures, key=str):
        parts.append("texture:%s" % tex)
    for path in [h.mesh_fbx] + list(h.anim_fbx_by_id.values()) + list(h.textures):
        if path and os.path.isfile(path):
            stat = os.stat(path)
            parts.append("file:%s:%d:%d"
                         % (os.path.abspath(path), stat.st_size, int(stat.st_mtime)))
        else:
            parts.append("file-missing:%s" % path)
    return hashlib.sha256("\n".join(str(p) for p in parts).encode("utf-8")).hexdigest()


def _snapshot_history(path, meta_path, exporter):
    """把即将被覆盖的清单复制成 historical 副本；无旧清单时返回 None。"""
    current = os.path.abspath(path)
    if not os.path.isfile(current):
        return None
    base = current[:-5] if current.lower().endswith(".json") else current
    stamp = datetime.now().strftime("%Y%m%dT%H%M%S.%f")
    history = "%s.historical.%s.json" % (base, stamp)
    suffix = 1
    while os.path.exists(history):
        history = "%s.historical.%s-%d.json" % (base, stamp, suffix)
        suffix += 1

    try:
        with open(current, encoding="utf-8") as f:
            old = json.load(f)
        if not isinstance(old, dict):
            old = {"manifest": current}
    except Exception:
        old = {"manifest": current}
    old["historical"] = True
    old["superseded_by"] = os.path.basename(current)
    old["superseded_at"] = _utc_now()
    _write_json(history, old)

    history_meta = {}
    if os.path.isfile(meta_path):
        try:
            with open(meta_path, encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                history_meta = dict(loaded)
        except Exception:
            pass
    history_meta.update({
        "exporter": history_meta.get("exporter") or exporter,
        "exported_at": history_meta.get("exported_at") or _utc_now(),
        "fingerprint": history_meta.get("fingerprint") or "historical-snapshot",
        "status": "historical",
        "historical": True,
        "superseded_by": os.path.basename(current),
        "source_manifest": current,
    })
    _write_json(_meta_path_for(history), history_meta)
    return history


def write_handoff(path, mesh_asset, mesh_fbx, skeleton_asset=None,
                  skeleton_name="", anim_fbx_by_id=None, textures=(),
                  morph_import=False, meta_sidecar=None,
                  exporter="dcc_blender.write_handoff", source_files=None,
                  fingerprint=None):
    """写出权威 handoff v1 清单及 meta sidecar，返回 manifest 路径。"""
    meta_path = os.path.abspath(meta_sidecar) if meta_sidecar else _meta_path_for(path)
    h = HandoffModel(
        mesh_asset=mesh_asset,
        mesh_fbx=mesh_fbx,
        skeleton_asset=skeleton_asset,
        skeleton_name=skeleton_name,
        anim_fbx_by_id=dict(anim_fbx_by_id or {}),
        textures=tuple(textures),
        morph_import=bool(morph_import),
        meta_sidecar=meta_path,
    )
    # meta 还没落盘，先校验核心字段，避免校验失败时污染 sidecar/历史副本。
    problems = validate_handoff(replace(h, meta_sidecar=""))
    if problems:
        raise ManifestError("; ".join(problems))

    previous = _snapshot_history(path, meta_path, exporter)
    meta = {
        "exporter": exporter,
        "exported_at": _utc_now(),
        "fingerprint": fingerprint or _fingerprint(h),
        "source_files": [str(p) for p in (source_files or [])],
        "mesh_asset": h.mesh_asset,
        "skeleton_asset": str(h.skeleton_asset or ""),
        "skeleton_name": h.skeleton_name,
        "status": "current",
    }
    if previous:
        meta["previous_manifest"] = previous
    _write_json(meta_path, meta)
    return write_manifest(h, path)

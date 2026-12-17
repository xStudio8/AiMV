# -*- coding: utf-8 -*-
"""contract/delivery.py — 017-E 交付合规数据模型（纯数据层）。

覆盖课程方案第十二章/第二章的交付合规三件：
  - license_manifest.json：每个第三方资产的来源、许可、署名、有效期
  - ai_disclosure.json：AI 生成/合成内容声明（显式标识 + 隐式元数据，
    按《人工智能生成合成内容标识办法》2025-09-01 施行口径）
  - 响度门禁：流媒体 −16 LUFS / 峰值 ≤ −1 dBTP（纯校验，测量由 ffmpeg 侧完成）

本模块是纯数据层：不 import unreal、不执行 ffmpeg（测量在 workflow 侧）。
"""
import json
import os

# 响度门禁默认口径
LOUDNESS_TARGET_LUFS = -16.0
LOUDNESS_TOLERANCE_LU = 1.0
PEAK_LIMIT_DBTP = -1.0

AI_DISCLOSURE_LABEL = "本作品部分或全部内容由人工智能（AI）生成或合成"


def build_license_manifest(asset_rows, extra_entries=None):
    """从资产台账生成 license_manifest 数据。

    asset_rows：asset_catalog 的资产行（asset_id/path/license/commercial_ok）。
    extra_entries：vendor 等附加条目 [{name, source, license, ...}]。
    返回 (manifest, errors)：errors 非空即不满足交付门禁（缺许可=阻断）。
    """
    errors = []
    entries = []
    for row in asset_rows or []:
        aid = row.get("asset_id", "<unknown>")
        license_name = row.get("license")
        commercial = row.get("commercial_ok")
        if not license_name:
            errors.append("资产 %s 缺 license（缺许可即阻断交付）" % aid)
            license_name = ""
        if commercial is not True:
            errors.append("资产 %s commercial_ok 未显式为 true" % aid)
        entries.append({
            "asset_id": aid,
            "path": row.get("path", ""),
            "license": license_name,
            "commercial_ok": bool(commercial) if commercial is not None else False,
            "source": row.get("source", ""),
            "attribution": row.get("attribution", ""),
        })
    for e in extra_entries or []:
        entries.append(dict({"asset_id": "", "path": "", "license": "",
                             "commercial_ok": False, "source": "",
                             "attribution": ""}, **e))
    manifest = {
        "schema": "license-manifest/v1",
        "entries": entries,
        "generated_by": "contract/delivery.py",
    }
    return manifest, errors


def build_ai_disclosure(episode_id, ai_segments, human_segments=None,
                        tts_model=None, voice_authorized=True):
    """生成 AI 生成/合成内容声明数据（显式 + 隐式元数据口径）。

    ai_segments：AI 生成/合成的内容清单 [{segment, kind(voice/video/fx), note}]
    voice_authorized：声音来源授权标志（False 即阻断交付）
    """
    errors = []
    if not episode_id:
        errors.append("episode_id 缺失")
    if not voice_authorized:
        errors.append("声音克隆未获书面授权——按红线禁止交付，回退预设音色")
    for s in ai_segments or []:
        if not s.get("kind"):
            errors.append("ai_segments 缺 kind: %r" % (s,))
    disclosure = {
        "schema": "ai-disclosure/v1",
        "episode_id": episode_id,
        "label_explicit": AI_DISCLOSURE_LABEL,
        "label_implicit": {
            "AIGenerated": True,
            "AIGC_SegmentCount": len(ai_segments or []),
        },
        "ai_segments": list(ai_segments or []),
        "human_segments": list(human_segments or []),
        "tts_model": tts_model or "",
    }
    return disclosure, errors


def validate_loudness(measured_lufs, measured_peak_dbtp,
                      target=None, peak_limit=None):
    """响度门禁纯校验；返回 errors 列表（空=达标）。

    measured_*：ffmpeg loudnorm 测量结果（workflow 侧执行）。
    """
    target = LOUDNESS_TARGET_LUFS if target is None else target
    peak_limit = PEAK_LIMIT_DBTP if peak_limit is None else peak_limit
    errors = []
    if measured_lufs is None:
        errors.append("响度未测量（loudnorm 无输出）")
    elif abs(measured_lufs - target) > LOUDNESS_TOLERANCE_LU:
        errors.append("响度 %.1f LUFS 偏离目标 %0.1f（容差 ±%0.1f LU）"
                      % (measured_lufs, target, LOUDNESS_TOLERANCE_LU))
    if measured_peak_dbtp is None:
        errors.append("峰值未测量")
    elif measured_peak_dbtp > peak_limit:
        errors.append("峰值 %.1f dBTP 超限 %0.1f dBTP" % (measured_peak_dbtp, peak_limit))
    return errors


def save_delivery(path, manifest, disclosure):
    """交付包：license_manifest + ai_disclosure 一并落盘（deliver/ 目录）。"""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(os.path.join(path, "license_manifest.json"), "w",
              encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    out = os.path.join(path, "ai_disclosure.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(disclosure, f, ensure_ascii=False, indent=2)
    return out

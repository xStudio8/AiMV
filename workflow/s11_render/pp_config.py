# -*- coding: utf-8 -*-
"""s11 渲染效果: bloom / 景深 / 运动模糊 / AO / SSR / 暗角 (纯 Python)。

模块功能：由 s01 的情绪数据出每段效果档与全片主档，与 s10 的 color_grade.json 合并成
一张 UE PostProcessSettings 属性表，写成 Saved/MV/pp_settings.json，供
_ue_tools/config_pp.py 写入 MV_PostProcess。情绪源按 显式 style_path → 同名 song-config
suno_style.json → 默认 song-config → 旧 workflow/s01_preprod/suno_style.json 收集，
歌名匹配者整体优先，最后才回退 sections.json 的 light 代理；错配只在 warnings 提示，
不中断渲染。只认含 sections[].energy 的文件，兼容多余字段。

分工：调色(白平衡/饱和/对比/gain/场景色偏/film)只由 s10 产出，本模块不覆盖；
      s11 只管镜头与画面效果。

s11 内部子步骤:
  S11-1 锁定镜头数据        —— steps.py S11-1 (相机剪辑覆盖全片, 时长锁定)
  S11-2 配置 UE PostProcess —— 本模块 build() + _ue_tools/config_pp.apply_file()
  S11-3 逐镜头渲染序列      —— ue/render_mv.py (MRQ 入口)
  S11-4 渲染质量检测        —— steps.py S11-4 (无黑帧 / 帧数完整)

shortcut: 全片主档由 PPV 承载；逐段效果值写到 sections[]，由 pp_track.py 转成
          Master 相机组件属性轨参与 MRQ 渲染，本模块只产出计划值，不碰 UE 资产。

用法:
    python Scripts/MV/workflow/s11_render/pp_config.py
"""
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_MV = os.path.dirname(os.path.dirname(_HERE))
if _MV not in sys.path:
    sys.path.insert(0, _MV)

from contract import sections as C  # noqa: E402
from contract.paths import (SECTIONS_JSON, COLOR_GRADE_JSON, PP_SETTINGS_JSON,  # noqa: E402
                            song_config_file, song_config_dir, SONG_ID_DEFAULT)

SCHEMA = "mv-pp-settings/v1"

# 镜头模板 -> 景深档 (fstop, 焦距 cm, 传感器宽 mm)。wide/high 深景, close 浅景
DOF = {
    "wide":  {"depth_of_field_fstop": 8.0, "depth_of_field_focal_distance": 500.0,
              "depth_of_field_sensor_width": 30.0},
    "side":  {"depth_of_field_fstop": 5.6, "depth_of_field_focal_distance": 420.0,
              "depth_of_field_sensor_width": 30.0},
    "close": {"depth_of_field_fstop": 2.0, "depth_of_field_focal_distance": 260.0,
              "depth_of_field_sensor_width": 30.0},
    "high":  {"depth_of_field_fstop": 4.0, "depth_of_field_focal_distance": 380.0,
              "depth_of_field_sensor_width": 30.0},
}
DEFAULT_TEMPLATE = "wide"
# 逐段Motion Blur / 暗角的微调幅度（高潮略降模糊、略升暗角；AO/SSR 沿用主档）
CLIMAX_MB_DELTA = -0.1
CLIMAX_VIGNETTE_DELTA = 0.05
CLIMAX_ENERGY = 0.75
# suno_style.json 缺失时的情绪代理 (sections.json 的 light 字段)
TONE_ENERGY = {"cold": 0.3, "neutral": 0.5, "warm": 0.85}
_OLD_STYLE_JSON = os.path.join(os.path.dirname(SECTIONS_JSON), "suno_style.json")

BASE = {
    "ambient_occlusion_intensity": 0.6,
    "ambient_occlusion_radius": 120.0,
    "screen_space_reflection_intensity": 60.0,   # UE 5.8 量程 0..100 (探针实测默认 100)
    "vignette_intensity": 0.35,
}


def _song_id(song):
    """歌名 → song_id：复用 contract 的既有映射（无映射时返回 None）。"""
    p = os.path.join(_MV, "contract", "outfit_preset_map.json")
    try:
        with open(p, "r", encoding="utf-8") as f:
            return json.load(f).get(song)
    except (OSError, ValueError):
        return None


def _style_candidates(doc, style_path=None):
    """显式 style_path 最高优先；其后是同名 song-config（目录存在才用）、旧 s01 源。"""
    out = []
    if style_path:
        out.append(style_path)
    sid = _song_id(doc.get("song"))
    if sid and os.path.isdir(song_config_dir(sid)):
        out.append(song_config_file(sid, "suno_style"))
    out.append(song_config_file(SONG_ID_DEFAULT, "suno_style"))
    out.append(_OLD_STYLE_JSON)
    return out


def _load_energy(path):
    """读候选源的 (sections[].energy, 原文档)；无文件/无最小 schema 时返回 None。"""
    if not os.path.isfile(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            style = json.load(f)
    except (OSError, ValueError):
        return None
    secs = style.get("sections") if isinstance(style, dict) else None
    if not isinstance(secs, list):
        return None
    by_id = {}
    for s in secs:
        if not isinstance(s, dict) or not s.get("id"):
            continue
        try:
            e = float(s["energy"])
        except (KeyError, TypeError, ValueError):
            continue
        if 0.0 <= e <= 1.0:
            by_id[s["id"]] = e
    return (by_id, style) if by_id else None


def _song_matches(style, song):
    if not song:
        return True  # sections.json 无歌名时不判定错配
    return any(str(style.get(k) or "").strip() == song
               for k in ("song", "title", "song_id"))


def _source_label(path):
    try:
        return os.path.relpath(path, _MV).replace(os.sep, "/")
    except ValueError:  # 显式 style_path 可能在别的盘
        return path


def sections_energy(doc, style_path=None):
    """段落 -> ({id, template, tone, energy, seconds}, 生效源, 歌名错配信息)。

    先按显式 → 同名 song-config → 默认 song-config → 旧 s01 的顺序收集合法候选，
    歌名匹配者整体优先于不匹配者；都找不到才回退 sections.json 的 light 代理。
    """
    matched, fallback = [], []
    song = doc.get("song")
    for p in _style_candidates(doc, style_path):
        got = _load_energy(p)
        if got is None:
            continue
        by_id, style = got
        row = (p, by_id, style)
        (matched if _song_matches(style, song) else fallback).append(row)
    picked = matched or fallback
    if picked:
        p, by_id, style = picked[0]
        source = _source_label(p)
        mismatch = None if _song_matches(style, song) else {
            "source": source,
            "style_song": style.get("title") or style.get("song") or style.get("song_id"),
            "sections_song": song}
    else:
        by_id, source, mismatch = {}, "sections.json:light", None
    rows = []
    for s in doc.get("sections") or []:
        sec = float(s.get("end", 0.0)) - float(s.get("start", 0.0))
        if sec <= 0:
            continue
        sid = s.get("id")
        tone = s.get("light") if s.get("light") in TONE_ENERGY else "neutral"
        e = by_id.get(sid)
        energy = e if e is not None else TONE_ENERGY[tone]
        energy = min(1.0, max(0.0, energy))
        rows.append({"id": sid,
                     "template": s.get("template") if s.get("template") in DOF
                     else DEFAULT_TEMPLATE,
                     "tone": tone, "energy": round(energy, 3),
                     "seconds": round(sec, 3)})
    return rows, source, mismatch


def effects(doc, style_path=None):
    """逐段效果表 + 全片主档。副歌/高潮(energy 高)拉高 bloom、开浅景深、略降模糊略升暗角。"""
    rows, source, mismatch = sections_energy(doc, style_path)
    total = sum(r["seconds"] for r in rows) or 1.0
    tpl_secs, energy_avg = {}, 0.0
    bpm = float(doc.get("bpm") or 120)
    # 快歌少糊 (拍点要清楚)，慢歌多一点流动感；逐段以此为主档值微调
    mb_base = 0.35 if bpm >= 140 else (0.5 if bpm >= 100 else 0.65)
    plans = []
    for r in rows:
        w = r["seconds"] / total
        tpl_secs[r["template"]] = tpl_secs.get(r["template"], 0.0) + r["seconds"]
        energy_avg += r["energy"] * w
        # 高潮段 bloom 加成，浅景深；平静段收 bloom，深景深
        e = r["energy"]
        bloom = 0.35 + 0.55 * e
        dof = dict(DOF[r["template"]])
        climax = e >= CLIMAX_ENERGY
        if climax and dof["depth_of_field_fstop"] > 4.0:
            dof["depth_of_field_fstop"] = 4.0   # 副歌开景深
        plans.append({"id": r["id"], "energy": r["energy"],
                      "bloom_intensity": round(bloom, 3), **dof,
                      "motion_blur_amount": round(
                          max(0.0, mb_base + (CLIMAX_MB_DELTA if climax else 0.0)), 3),
                      "vignette_intensity": round(
                          BASE["vignette_intensity"]
                          + (CLIMAX_VIGNETTE_DELTA if climax else 0.0), 3),
                      "ambient_occlusion_intensity": BASE["ambient_occlusion_intensity"],
                      "screen_space_reflection_intensity": BASE["screen_space_reflection_intensity"]})
        r["bloom_intensity"] = round(bloom, 3)

    tpl = max(DOF, key=lambda t: (tpl_secs.get(t, 0.0), -list(DOF).index(t)))
    main = dict(BASE)
    main.update(DOF[tpl])
    main["bloom_intensity"] = round(0.35 + 0.55 * energy_avg, 3)
    main["bloom_threshold"] = 0.9
    main["motion_blur_amount"] = mb_base
    meta = {"template": tpl, "bpm": bpm, "energy": round(energy_avg, 3),
            "energy_source": source, "sections": rows}
    if mismatch:
        meta["style_mismatch"] = mismatch
    return main, plans, meta


def build(sections_path=None, grade_path=None, style_path=None, out_path=None):
    """合并 s10 调色 + s11 效果，落盘 pp_settings.json，返回 dict。"""
    path = sections_path or SECTIONS_JSON
    doc = C.load(path)
    errs = C.validate(doc)
    if errs:
        raise ValueError("sections.json 不合法: %s" % "; ".join(errs))
    fx, plans, meta = effects(doc, style_path)

    color, warnings = {}, []
    if meta.get("style_mismatch"):
        mm = meta["style_mismatch"]
        warnings.append("!! 情绪源歌名错配: %s (style=%s, sections.json=%s)；"
                        "energy 仅作兜底，请先跑 s01 生成同名 suno_style.json"
                        % (mm["source"], mm["style_song"], mm["sections_song"]))
    gp = grade_path or COLOR_GRADE_JSON
    if os.path.isfile(gp):
        with open(gp, "r", encoding="utf-8") as f:
            grade = json.load(f)
        color = dict(grade.get("settings") or {})
        meta["color_tone"] = grade.get("tone")
    else:
        warnings.append("缺 %s (先跑 s10 colorist.py): 本次只写渲染效果, 不写调色"
                        % os.path.basename(gp))

    dup = set(color) & set(fx)
    if dup:
        raise ValueError("调色与渲染效果属性重名: %s" % ", ".join(sorted(dup)))
    merged = {}
    merged.update(color)
    merged.update(fx)
    data = {
        "schema": SCHEMA,
        "song": doc.get("song"),
        "source": os.path.basename(path),
        "color": color,
        "effects": fx,
        "merged": merged,
        "sections": plans,
        "meta": meta,
        "warnings": warnings,
    }
    _selfcheck(data)
    out = out_path or PP_SETTINGS_JSON
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    return data


def _selfcheck(data):
    """合并表必须等于两部分之并，景深三件套齐全，逐段能量在 0..1。"""
    assert set(data["merged"]) == set(data["color"]) | set(data["effects"]), \
        "merged 与 color+effects 不一致"
    for k in ("depth_of_field_fstop", "motion_blur_amount", "bloom_intensity",
              "vignette_intensity", "ambient_occlusion_intensity",
              "screen_space_reflection_intensity"):
        assert k in data["merged"], "缺渲染效果属性 %s" % k
    for k in ("bloom_intensity", "motion_blur_amount", "vignette_intensity",
              "ambient_occlusion_intensity", "screen_space_reflection_intensity"):
        assert all(k in p for p in data["sections"]), "逐段缺 %s" % k
    assert 0.0 <= data["merged"]["motion_blur_amount"] <= 1.0, "motion_blur 越界"
    assert all(0.0 <= p["energy"] <= 1.0 for p in data["sections"]), "逐段能量越界"
    assert len(data["sections"]) >= 1, "逐段效果表为空"


def main():
    data = build()
    m = data["meta"]
    print("[pp_config] %s -> %s" % (data["schema"], PP_SETTINGS_JSON))
    print("  主模板 = %s (bpm %.0f, energy %.2f)  调色主调 = %s"
          % (m["template"], m["bpm"], m["energy"], m.get("color_tone")))
    print("  情绪来源 = %s" % m["energy_source"])
    print("  合并 %d 项: %s" % (len(data["merged"]),
                              ", ".join(sorted(data["merged"]))))
    for p in data["sections"]:
        print("  %-12s e=%.2f bloom=%.2f f/%.1f" %
              (p["id"], p["energy"], p["bloom_intensity"],
               p["depth_of_field_fstop"]))
    for w in data["warnings"]:
        print("  WARN %s" % w)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

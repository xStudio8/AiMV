# -*- coding: utf-8 -*-
"""s07 特效：单一特效槽位配置（纯 Python，不改 UE 资产）。

模块功能：把特效需求映射成"一槽一需求"的配置清单，约束 maxLum≤142、alpha 无黑边。
UE 侧由 s09/s11 根据配置挂 Niagara/材质参数；本模块只产配置与门禁校验。
"""
from __future__ import annotations

import json
import os

MAX_LUM = 142.0  # Assets/mv/AGENTS.md 门禁：高光/自发光 ≤142


def validate_slots(fx_list):
    """校验特效槽：单一需求、发光上限、附件存在 → (ok, errors)。"""
    errs = []
    demands = [x.get("demand") for x in fx_list if x.get("demand")]
    dup = {d for d in demands if demands.count(d) > 1}
    if dup:
        errs.append("同一需求占用多个槽位: %s" % sorted(dup))
    for i, fx in enumerate(fx_list):
        if not fx.get("slot"):
            errs.append("fx[%d] 缺 slot" % i)
        if not fx.get("demand"):
            errs.append("fx[%d] 缺 demand" % i)
        lum = fx.get("max_lum", MAX_LUM)
        if float(lum) > MAX_LUM:
            errs.append("fx[%d].max_lum=%s 超过 %s" % (i, lum, MAX_LUM))
        if fx.get("alpha_black_edge"):
            errs.append("fx[%d] alpha 有黑边" % i)
    return not errs, errs


def build_config(song_id, demands, fx_list=None):
    """从特效需求构造一槽一需求配置；fx_list 提供时直接校验。"""
    slots = fx_list if fx_list else [
        {"slot": chr(ord("A") + i), "demand": d, "max_lum": MAX_LUM,
         "alpha_black_edge": False}
        for i, d in enumerate(demands)
    ]
    ok, errs = validate_slots(slots)
    return {"schema": "mv-fx/v1", "song_id": song_id,
            "max_lum": MAX_LUM, "fx": slots, "valid": ok, "errors": errs}


def write_config(song_id, out_dir, demands, fx_list=None):
    """写 fx_config.json 到 Scripts/MV/config/<song_id>/，返回路径与数据。"""
    data = build_config(song_id, demands, fx_list)
    os.makedirs(out_dir, exist_ok=True)
    p = os.path.join(out_dir, "fx_config.json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return p, data

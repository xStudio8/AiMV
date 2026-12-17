# -*- coding: utf-8 -*-
"""light_presets — MV 舞台灯光模板契约层 (纯 Python, 不依赖 unreal)。

模块功能：加载/校验 contract/light_presets.json (灯光模板单一事实源)，
提供 light_tone(cold/neutral/warm) + energy -> 预设 的解析，
供 workflow/s08_light/build.py 与 tools 编辑器驱动复用。

数据 schema: mv-light-presets/v1
设计依据: Docs/音乐MV-短片-制作工作流管线.md §6 舞台灯光模板库;
         Docs/00-角色-PBR/PBR-角色母材质系统-开发方案.md T1 (MPC 同构思路)。
"""
import json
import os

_HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_PATH = os.path.join(_HERE, "light_presets.json")

KNOWN_TONES = {"cold", "neutral", "warm"}


class LightPresetsError(Exception):
    pass


def load(path=None):
    try:
        with open(path or DEFAULT_PATH, "r", encoding="utf-8") as f:
            d = json.load(f)
    except FileNotFoundError:
        raise LightPresetsError("light_presets.json not found: %s" % (path or DEFAULT_PATH))
    except json.JSONDecodeError as e:
        raise LightPresetsError("invalid JSON in light_presets.json: %s" % e)
    errs = validate(d)
    if errs:
        raise LightPresetsError("; ".join(errs))
    return d


def validate(d):
    errs = []
    if d.get("schema") != "mv-light-presets/v1":
        errs.append("schema must be mv-light-presets/v1")
    presets = d.get("presets")
    if not isinstance(presets, list) or not presets:
        errs.append("presets must be a non-empty list")
        return errs
    ids = set()
    for p in presets:
        pid = p.get("id")
        if not pid or not pid.islower() or not pid.replace("_", "").isalnum():
            errs.append("preset id '%s' must be lowercase english" % pid)
        if pid in ids:
            errs.append("duplicate preset id: %s" % pid)
        ids.add(pid)
        emin, emax = p.get("energy_min"), p.get("energy_max")
        if not (isinstance(emin, int) and isinstance(emax, int) and 1 <= emin <= emax <= 10):
            errs.append("preset %s energy range invalid" % pid)
        tones = p.get("light_tone", [])
        if not isinstance(tones, list) or any(t not in KNOWN_TONES for t in tones):
            errs.append("preset %s light_tone must be subset of %s" % (pid, sorted(KNOWN_TONES)))
        if "key" not in p.get("lights", {}):
            errs.append("preset %s missing lights.key" % pid)
    return errs


def resolve(d, tone=None, energy=None):
    """按 energy 区间优先、light_tone 兜底选预设; 都不中回 defaults.fallback_preset。

    返回 (preset dict 或 None)。sections.json 无 energy 字段时 energy 传 None。
    """
    presets = d.get("presets", [])
    if energy is not None:
        for p in presets:
            if p.get("energy_min") <= energy <= p.get("energy_max"):
                return p
    if tone:
        for p in presets:
            if tone in p.get("light_tone", []):
                return p
    fb = d.get("defaults", {}).get("fallback_preset")
    return next((p for p in presets if p.get("id") == fb), None)


def cli():
    import argparse
    p = argparse.ArgumentParser(description="check contract/light_presets.json")
    p.add_argument("--check", action="store_true")
    args = p.parse_args()
    d = load()
    print("OK: %d presets (%s)" % (len(d["presets"]), ", ".join(p["id"] for p in d["presets"])))


if __name__ == "__main__":
    cli()

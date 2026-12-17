# -*- coding: utf-8 -*-
"""s08 灯光: 段落灯光 / 三点布光 (owner: mv_pipeline_sections_fill.py + mv_pipeline_ue.py)。"""
import os
import sys

_SETUP = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _SETUP not in sys.path:
    sys.path.insert(0, _SETUP)

import unreal  # noqa: E402

from mv_common import get_world, log, step  # noqa: E402
from contract import light_presets  # noqa: E402


def _load_presets():
    """加载灯光模板 (mv-light-presets/v1); 加载失败回退内置最小表。"""
    try:
        return light_presets.load()
    except Exception as e:
        log("WARN: light_presets 加载失败, 回退内置最小表: %s" % e)
        return None


def apply_light(sec, energy=None):
    """按段 light/energy 解析模板调舞台主光色温/强度 (作用于全轨, 各段以最后一段为准)。"""
    d = _load_presets()
    if d:
        p = light_presets.resolve(d, tone=sec.get("light"), energy=energy)
        if not p:
            return
        key = p["lights"]["key"]
        temp, boost = float(key["temperature"]), float(key["intensity"]) / 8.0
        pid = p["id"]
    else:
        fallback = {"cold": (8500.0, 1.2), "neutral": (6500.0, 1.0), "warm": (3800.0, 1.3)}
        preset = fallback.get(sec.get("light"))
        if not preset:
            return
        temp, boost = preset
        pid = sec.get("light")
    world = get_world()
    # 场景无 DirectionalLight; 段落灯光作用于 MV_KeyLight (SpotLight, 三点布光主灯)
    for a in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.SpotLight):
        if a.get_actor_label() != "MV_KeyLight":
            continue
        comp = a.get_editor_property("root_component")
        try:
            comp.set_editor_property("use_temperature", True)  # 不开则 temperature 无效
            comp.set_editor_property("temperature", temp)
            comp.set_editor_property("intensity", 8.0 * boost)
            log("light[%s] preset=%s temp=%.0fK intensity=%.1f" % (sec.get("light"), pid, temp, 8.0 * boost))
        except Exception as e:
            log("light set err: %s" % e)
        break  # 修: 不能 return, 否则下面的模板 EV 永远写不到 (段落曝光模板失效)
    # 模板曝光: EV 归 apply_light 独占 (setup_lighting 只建灯不写 EV, 避免互相覆盖)
    ev = (d or {}).get("defaults", {}).get("exposure", {}).get("ev_compensation") if d else None
    if ev is None and d and p:
        ev = (p.get("exposure") or {}).get("ev_compensation")
    if ev is None:
        return
    try:
        for a in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.PostProcessVolume):
            if a.get_actor_label() != "MV_PostProcess":
                continue
            settings = a.get_editor_property("settings")
            for prop in ("auto_exposure_bias", "exposure_compensation"):
                try:
                    settings.set_editor_property(prop, float(ev))
                    settings.set_editor_property("override_" + prop, True)
                    break
                except Exception:
                    continue
            a.set_editor_property("settings", settings)
            log("light[%s] preset=%s ev=%s" % (sec.get("light"), pid, ev))
            break
    except Exception as e:
        log("WARN: 模板曝光写入失败: %s" % e)


@step("setup lighting & post process")
def setup_lighting(cfg):
    import math
    li = cfg.get("LIGHTING") or {}
    if not li.get("enabled"):
        log("lighting disabled, skip")
        return True
    world = get_world()
    made = 0

    def aim_at(actor, target):
        dirv = unreal.Vector(*target) - actor.get_actor_location()
        if dirv.length() > 1.0:
            yaw = unreal.MathLibrary.atan2(dirv.y, dirv.x)
            pitch = unreal.MathLibrary.atan2(dirv.z, math.sqrt(dirv.x ** 2 + dirv.y ** 2))
            actor.set_actor_rotation(unreal.Rotator(pitch, yaw, 0.0), False)

    for name, cls, spec in (
        ("MV_KeyLight", unreal.SpotLight, li.get("key")),
        ("MV_RimLight", unreal.SpotLight, li.get("rim")),
        ("MV_FillLight", unreal.PointLight, li.get("fill")),
    ):
        if not spec:
            continue
        actor = None
        for a in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.Light):
            if a.get_actor_label() == name:
                actor = a
                break
        if not actor:
            actor = unreal.EditorLevelLibrary.spawn_actor_from_class(
                cls, unreal.Vector(*spec["loc"]), unreal.Rotator())
            actor.set_actor_label(name)
            made += 1
        actor.set_actor_location(unreal.Vector(*spec["loc"]), False, False)
        aim_at(actor, cfg.get("SPAWN_LOC", (0, 0, 0)))
        for c in actor.get_components_by_class(unreal.LightComponent):
            c.set_editor_property("intensity", float(spec["intensity"]))
            try:
                c.set_editor_property("light_color", unreal.Color(
                    spec["color"][0], spec["color"][1], spec["color"][2], 1.0))
            except Exception:
                pass
            break
    pp = None
    for a in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.PostProcessVolume):
        if a.get_actor_label() == "MV_PostProcess":
            pp = a
            break
    if not pp:
        pp = unreal.EditorLevelLibrary.spawn_actor_from_class(
            unreal.PostProcessVolume, unreal.Vector(0.0, 0.0, 100.0), unreal.Rotator())
        pp.set_actor_label("MV_PostProcess")
        made += 1
    try:
        pp.set_editor_property("unbound", True)
        settings = pp.get_editor_property("settings")
        ev = float(li.get("post_exposure", 0.5))
        for prop in ("auto_exposure_bias", "exposure_compensation"):
            try:
                settings.set_editor_property(prop, ev)
                break
            except Exception:
                continue
        pp.set_editor_property("settings", settings)
    except Exception as e:
        log("WARN: 后处理设置失败: %s" % e)
    log("lighting ready (%d newly spawned)" % made)
    return True

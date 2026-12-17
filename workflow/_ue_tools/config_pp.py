# -*- coding: utf-8 -*-
"""UE Python: 把 pp_settings.json 写进关卡里的 MV_PostProcess (unbound PostProcessVolume)。

模块功能：UE PostProcess 的唯一写入口。s10 的调色参数与 s11 的渲染效果参数都经此落地。
写入后必须保存关卡 —— MRQ 是独立进程从磁盘加载 .umap，不保存的 Volume 出片时不存在
（实测「加 PPV 前后两帧 MD5 一致」的根因，不是 PP 对 MRQ 无效）。

调用方: workflow/s11_render/steps.py 的 S11-2 (fix 动作)；
        也可在编辑器 Output Log 里 apply_file() 手动跑。

约束: 只写 pp_settings.json 里列出的属性，不碰 s08 的曝光/EV。
"""
import json
import os

import unreal

LABEL = "MV_PostProcess"
SETTINGS_JSON = os.path.join(unreal.Paths.project_dir(), "Saved", "MV", "pp_settings.json")
RENDER_MAP = "MV_Stage"


def ensure_volume():
    """返回当前关卡的 MV_PostProcess；缺失则新建 (unbound = 全图生效)。"""
    world = unreal.EditorLevelLibrary.get_editor_world()
    for a in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.PostProcessVolume):
        if a.get_actor_label() == LABEL:
            return a, False
    vol = unreal.EditorLevelLibrary.spawn_actor_from_class(
        unreal.PostProcessVolume, unreal.Vector(0.0, 0.0, 100.0), unreal.Rotator())
    vol.set_actor_label(LABEL)
    return vol, True


def _coerce(settings, prop, val):
    """按属性当前类型把 list 转成 Vector4 / LinearColor；属性不存在返回 None。"""
    try:
        cur = settings.get_editor_property(prop)
    except Exception:
        return None
    if cur is None:
        return None
    if isinstance(val, list) and not isinstance(cur, (unreal.Vector4, unreal.LinearColor)):
        return None   # 属性类型不是向量/颜色：不硬塞，交给调用方记 skip
    if isinstance(cur, unreal.Vector4):
        vals = [float(v) for v in val] if isinstance(val, (list, tuple)) else [float(val)] * 4
        return unreal.Vector4(*(vals + [0.0] * (4 - len(vals)))[:4])
    if isinstance(cur, unreal.LinearColor):
        vals = [float(v) for v in val] if isinstance(val, (list, tuple)) else [float(val)] * 4
        return unreal.LinearColor(*(vals + [0.0] * (4 - len(vals)))[:4])
    if isinstance(cur, bool):
        return bool(val)
    if isinstance(cur, int) and not isinstance(cur, bool):
        return int(round(float(val)))
    return float(val)


def _override_flag(settings, prop, value=None):
    """读写 PostProcessSettings 的 bOverride_* 位；UE Python 名去掉 b 前缀。

    不打开 override，值写进去也不会参与渲染 —— 这是「PPV 改了没效果」的常见根因。
    """
    for flag in ("override_" + prop, "b_override_" + prop):
        try:
            if value is None:
                return flag, bool(settings.get_editor_property(flag))
            settings.set_editor_property(flag, bool(value))
            return flag, True
        except Exception:
            continue
    return None, None


def apply(settings_dict, save=True):
    """把属性表写进 MV_PostProcess 并保存关卡。返回 (applied, skipped, saved)。"""
    vol, created = ensure_volume()
    s = vol.get_editor_property("settings")
    applied, skipped = {"__created__": created}, {}
    for prop, val in settings_dict.items():
        cv = _coerce(s, prop, val)
        if cv is None:
            skipped[prop] = "属性不存在"
            continue
        try:
            s.set_editor_property(prop, cv)
            flag, ok = _override_flag(s, prop, True)
            applied[prop] = val
            if flag is None:
                unreal.log_warning("[config_pp] %s 无 override 位，值可能不生效" % prop)
        except Exception as e:
            skipped[prop] = repr(e)[:120]
    vol.set_editor_property("settings", s)
    saved = bool(unreal.EditorLevelLibrary.save_current_level()) if save else False
    applied.pop("__created__")
    return applied, skipped, saved


def read_back(keys):
    """读回当前 Volume 上的属性值 (只读，用于 S11-2 的 validate)。"""
    vol, created = ensure_volume()
    if created:
        return {}, True
    s = vol.get_editor_property("settings")
    out, overrides_off = {}, []
    for prop in keys:
        try:
            v = s.get_editor_property(prop)
        except Exception:
            continue
        if v is None:
            continue
        # UE 5.8 的 Vector4 不可迭代，必须按分量取
        if isinstance(v, unreal.Vector4):
            out[prop] = [round(v.x, 4), round(v.y, 4), round(v.z, 4), round(v.w, 4)]
        elif isinstance(v, unreal.LinearColor):
            out[prop] = [round(v.r, 4), round(v.g, 4), round(v.b, 4), round(v.a, 4)]
        else:
            out[prop] = round(float(v), 4)
        flag, on = _override_flag(s, prop)
        if flag is not None and not on:
            overrides_off.append(prop)
    out["__overrides_off"] = overrides_off
    return out, False


def apply_file(path=None):
    """读 pp_settings.json 的 merged 段并写入。返回 (applied, skipped, saved)。"""
    p = path or SETTINGS_JSON
    with open(p, "r", encoding="utf-8") as f:
        data = json.load(f)
    applied, skipped, saved = apply(data["merged"])
    unreal.log("[config_pp] %s: %d 项写入, %d 跳过, saved=%s"
               % (os.path.basename(p), len(applied), len(skipped), saved))
    for k, v in skipped.items():
        unreal.log_warning("[config_pp] 跳过 %s: %s" % (k, v))
    return applied, skipped, saved

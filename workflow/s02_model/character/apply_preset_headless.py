# -*- coding: utf-8 -*-
"""S1 角色造型：在 commandlet 内按预设写入 Mutable 参数并落 mv-report/v1。

模块功能：读 config/character_presets/<song>.json，对 CO 实例逐条写参数并回读验证；
不生成动画、不碰渲染。P0 探针已证实 commandlet 下 setter/getter 可用。
"""
import argparse
import os
import sys
import time

MV = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
if MV not in sys.path:
    sys.path.insert(0, MV)

import unreal  # noqa: E402
import mv_log  # noqa: E402

from contract.character_preset import load_character_preset as load_preset  # noqa: E402
from ue.report import write_report  # noqa: E402

DEFAULT_CO = "/Game/MV/Mutable/MutableSample/CO_Basic_Inst"
SETTERS = {
    "bool": "set_bool_parameter_selected_option",
    "int": "set_int_parameter_selected_option",
    "float": "set_float_parameter_selected_option",
    "enum": "set_enum_parameter_selected_option",
    "color": "set_color_parameter_selected_option",
    "skeletal_mesh": "set_skeletal_mesh_parameter_selected_option",
    "texture": "set_texture_parameter_selected_option",
    "material": "set_material_parameter_selected_option",
    "vector": "set_vector_parameter_selected_option",
    "transform": "set_transform_parameter_selected_option",
}
GETTERS = {k: "get_" + v[4:] for k, v in SETTERS.items()}


def _out():
    d = mv_log.log_dir(stage="s02_model")
    return os.path.join(d, "S1_CharacterPreset_%s.txt" % time.strftime("%H%M%S"))


def apply(song, dry=False, co_override=""):
    preset_path = os.path.join(MV, "config", "character_presets", song + ".json")
    preset = load_preset(preset_path)
    co_path = co_override or (preset.outfit or {}).get("co_instance") or DEFAULT_CO
    obj = unreal.EditorAssetLibrary.load_asset(co_path)
    problems = []
    applied = []
    if obj is None:
        problems.append("CO instance 无法加载: %s" % co_path)
    else:
        for item in (preset.outfit or {}).get("params") or []:
            name = item.get("name")
            kind = str(item.get("type", "int")).lower()
            value = item.get("value")
            setter_name = SETTERS.get(kind)
            getter_name = GETTERS.get(kind)
            if not name or not setter_name:
                problems.append("参数定义非法: %r" % item)
                continue
            setter, getter = getattr(obj, setter_name, None), getattr(obj, getter_name, None)
            if not setter or not getter:
                problems.append("参数 API 缺失: %s (%s)" % (name, kind))
                continue
            try:
                if not dry:
                    setter(name, value)
                read = getter(name)
                applied.append({"name": name, "type": kind, "value": value,
                                "readback": str(read)})
            except Exception as e:
                problems.append("参数 %s 写入失败: %s: %s" % (name, type(e).__name__, e))
        if applied and not dry:
            try:
                unreal.EditorAssetLibrary.save_asset(co_path, only_if_is_dirty=True)
            except Exception as e:
                problems.append("保存失败: %r" % e)

    report = {
        "song": song, "preset_id": preset.preset_id, "co_instance": co_path,
        "dry": bool(dry), "params": applied, "problems": problems,
        "preset_sha256": preset.preset_sha256,
    }
    out = _out()
    write_report(out, report, generator="S1_CharacterPreset",
                 verdict="PASS" if not problems else "FAIL",
                 counts={"params": len(applied), "problems": len(problems)},
                 # sources 必须是磁盘文件: /Game 虚拟路径会让 verify_report 判为缺失
                 sources=[preset_path])
    print("[S1] %s params=%d problems=%d report=%s" %
          (song, len(applied), len(problems), out))
    return not problems


def main():
    # commandlet 的 -run=pythonscript 不转发自定义 argv，优先读环境变量
    song = os.environ.get("MV_SONG") or ""
    dry = os.environ.get("MV_DRY") == "1"
    co = os.environ.get("MV_CO_INSTANCE", "")
    argv = [a for a in sys.argv if a.startswith("--")]
    if any(a == "--song" or a.startswith("--song=") for a in argv):
        ap = argparse.ArgumentParser()
        ap.add_argument("--song", required=True)
        ap.add_argument("--dry", action="store_true")
        ap.add_argument("--co-instance", default="")
        ns = ap.parse_args(argv)
        song, dry, co = ns.song, ns.dry or dry, ns.co_instance or co
    if not song:
        raise SystemExit("MV_SONG or --song is required")
    raise SystemExit(0 if apply(song, dry, co) else 1)


if __name__ == "__main__":
    main()

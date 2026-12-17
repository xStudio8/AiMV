# -*- coding: utf-8 -*-
"""定向探测: 枚举 Showcase 全部组件的绑定 CO, 找到 ReshapeMesh 组件并全档驱动 Skinny。"""
import json
import os
import sys
import unreal

MARK = "===BODYPROBE==="

_HERE = os.path.dirname(os.path.abspath(__file__))
_PROJ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(_HERE)))))
sys.path.insert(0, os.path.join(_PROJ, "Scripts", "MV"))
from mv_log import report_path, write_report  # noqa: E402

unreal.EditorLevelLibrary.load_level("/Game/Showcase/Maps/Showcase")
ar = unreal.AssetRegistryHelpers.get_asset_registry()
ar.scan_paths_synchronous(["/Game/Character"], True)

rows = []
for a in unreal.EditorLevelLibrary.get_all_level_actors():
    for c in a.get_components_by_class(unreal.ActorComponent):
        try:
            cn = c.get_class().get_name().lower()
            if "customizableskeletal" not in cn:
                continue
            inst = None
            for prop in ("customizable_object_instance", "customizable_object",
                         "instance", "object"):
                try:
                    v = c.get_editor_property(prop)
                    if v is not None:
                        inst = v
                        break
                except Exception:
                    continue
            bound = ""
            if inst is not None and hasattr(inst, "get_customizable_object"):
                co = inst.get_customizable_object()
                bound = str(co.get_name()) if co else "none"
            has_skinny = False
            if inst is not None and hasattr(inst, "contains_float_parameter"):
                try:
                    has_skinny = inst.contains_float_parameter("Skinny")
                except Exception:
                    pass
            rows.append({"actor": a.get_name(), "bound": bound,
                         "has_skinny": has_skinny})
            if has_skinny:
                # 全档驱动
                steps = []
                for w in (0.0, 0.25, 0.5, 0.75, 1.0):
                    try:
                        inst.set_float_parameter_selected_option("Skinny", w)
                        got = inst.get_float_parameter_selected_option("Skinny")
                        steps.append({"set": w, "got": got, "ok": abs(got - w) < 1e-4})
                    except Exception as e:
                        steps.append({"error": repr(e)[:80]})
                rows.append({"SKINNY_DRIVE": steps})
        except Exception as e:
            rows.append({"error": repr(e)[:80]})

out = json.dumps(rows, ensure_ascii=False, indent=1, default=str)
write_report("mh_body_probe_result.txt", out)
unreal.log(MARK + " probe done, rows=%d" % len(rows))
print(out[:3000])

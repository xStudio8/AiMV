# -*- coding: utf-8 -*-
import os, unreal, json

OUT = {}
a = unreal.load_asset("/Game/Characters/NPR/iva/RTG_iva.RTG_iva")
c = unreal.IKRetargeterController.get_controller(a)

# Root settings 结构字段
try:
    rs = c.get_root_settings()
    OUT["root_settings_props"] = {}
    for p in ("root_motion_bone", "root_motion_source", "propagate_to_children",
              "translation_offset", "rotation_offset", "scale_offset", "root_height_offset"):
        try:
            OUT["root_settings_props"][p] = str(rs.get_editor_property(p))
        except Exception:
            pass
    OUT["root_settings_repr"] = str(rs)[:500]
except Exception as e:
    OUT["root_settings_err"] = str(e)[:200]

# 全局设置
try:
    OUT["global_settings"] = str(c.get_global_settings())[:500]
except Exception as e:
    OUT["global_settings_err"] = str(e)[:150]

# FK Chains 的链映射状态
for method in ("get_all_chain_settings",):
    try:
        v = getattr(c, method)()
        OUT[method] = str(v)[:1500]
    except Exception as e:
        OUT[method + "_err"] = str(e)[:150]

# 各 op 的 controller: 尝试拿到 FK Chains 的 chain map
for i in range(c.get_num_retarget_ops()):
    name = str(c.get_op_name(i))
    try:
        oc = c.get_op_controller(i)
        props = {}
        for p in ("chain_mapping", "chain_settings", "source_chains", "enabled"):
            try:
                props[p] = str(oc.get_editor_property(p))[:400]
            except Exception:
                pass
        OUT.setdefault("op_controllers", {})[name] = props or str(oc)[:200]
    except Exception as e:
        OUT.setdefault("op_controllers", {})[name] = "ERR " + str(e)[:120]

with open(os.path.join(os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                   "..", "..", "..", "..", "..", "..")),
                       "Saved", "MV", "Log", "20261105", "_probe_root_settings.txt"), "w", encoding="utf-8") as f:
    f.write(json.dumps(OUT, ensure_ascii=False, indent=2))

# -*- coding: utf-8 -*-
"""只读诊断: 检查用户点名的重定向动画为何不生效。"""
# 目录重组: 自动上溯定位 MV 根(含 mv_log.py), 与脚本所在层级无关
import os as _os, sys as _sys
_p = _os.path.dirname(_os.path.abspath(__file__))
while _p and not _os.path.isfile(_os.path.join(_p, 'mv_log.py')):
    _q = _os.path.dirname(_p)
    if _q == _p:
        break
    _p = _q
if _p and _p not in _sys.path:
    _sys.path.insert(0, _p)

import unreal

from mv_log import write_report

L = []


def p(s):
    L.append(str(s))


TARGETS = [
    "/Game/Characters/Motions/Retargeted_GASP/LookAtPOI_test_crouch_loop",
    "/Game/Characters/Motions/Retargeted_GASP/M_Neutral_Walk_Loop_F",
    "/Game/Characters/Motions/Retargeted_GASP_To_FBX/M_Neutral_Walk_Loop_F",
]
PROPS = ("skeleton", "sequence_length", "frame_rate", "number_of_frames",
         "additive_anim_type", "retarget_source", "bone_compression_settings",
         "curve_compression_settings", "compressed_track_to_skeleton_map_table",
         "authored_sync_markers", "asset_import_data")

for path in TARGETS:
    a = unreal.load_asset(path)
    p("=" * 60)
    p("ASSET %s -> %s" % (path, a.get_class().get_name() if a else "MISSING"))
    if not a:
        continue
    for n in PROPS:
        try:
            v = a.get_editor_property(n)
            if hasattr(v, "__len__") and not isinstance(v, str):
                v = "len=%d %s" % (len(v), str(v)[:160])
            p("  %s = %s" % (n, v))
        except Exception as e:
            p("  %s = ERR(%s)" % (n, str(e)[:110]))
    for fn in ("get_play_length", "get_number_of_frames", "get_bone_track_names",
               "get_all_bone_names", "get_time_at_frame"):
        f = getattr(a, fn, None)
        if f:
            try:
                v = f() if fn != "get_time_at_frame" else f(0)
                p("  %s() = %s" % (fn, ("len=%d %s" % (len(v), str(v)[:160]))
                                   if hasattr(v, "__len__") else str(v)))
            except Exception as e:
                p("  %s() ERR %s" % (fn, str(e)[:110]))

p("=" * 60)
p("AnimationBlueprintLibrary=%s AnimationLibrary=%s" % (
    hasattr(unreal, "AnimationBlueprintLibrary"), hasattr(unreal, "AnimationLibrary")))
for cls_name in ("AnimationBlueprintLibrary", "AnimationLibrary"):
    cls = getattr(unreal, cls_name, None)
    if cls:
        p("%s methods: %s" % (cls_name, ", ".join(
            x for x in dir(cls) if "track" in x.lower() or "curve" in x.lower())[:600]))

for m in ("/Game/Characters/NPR/FBX/lanruo_Apose/lanruo_Apose",
          "/Game/Characters/Rig/MMD/MMD_Standard_Mesh",
          "/Game/MMDModels/lanruo_Apose/Model/lanruo_Apose",
          "/Game/Characters/NPR/ABP_Post_lanruo_Apose"):
    o = unreal.load_asset(m)
    if not o:
        p("ASSET %s MISSING" % m)
        continue
    try:
        p("ASSET %s class=%s skeleton=%s" % (
            m, o.get_class().get_name(),
            o.get_editor_property("skeleton").get_path_name()))
    except Exception as e:
        p("ASSET %s class=%s no-skeleton(%s)" % (m, o.get_class().get_name(), str(e)[:80]))

write_report("_lookat_probe_result.txt", "\n".join(L))

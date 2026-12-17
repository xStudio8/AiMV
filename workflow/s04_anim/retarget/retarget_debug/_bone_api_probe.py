# -*- coding: utf-8 -*-
"""只读: 找可靠的骨骼名列表 API。"""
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


m = unreal.load_asset("/Game/Characters/NPR/FBX/lanruo_Apose/lanruo_Apose")
skel = m.get_editor_property("skeleton")
p("skeleton=%s" % skel.get_path_name())
p("skeleton methods=%s" % [x for x in dir(skel) if "bone" in x.lower() or "ref" in x.lower()])
try:
    tree = skel.get_editor_property("bone_tree")
    p("bone_tree len=%d type0=%s" % (len(tree), type(tree[0]).__name__))
    names = []
    for t in tree:
        try:
            names.append(str(t.get_editor_property("name")))
        except Exception as ex:
            names.append("ERR:%s" % str(ex)[:60])
    p("names=%d first10=%s" % (len(names), names[:10]))
    for b in ("左肩", "肩_l", "左足", "足_l", "センター", "上半身", "首", "頭",
              "左手首", "手首_l", "右足首", "足首_r"):
        p("  %-10s = %s" % (b, b in names))
except Exception as ex:
    p("bone_tree EXC %r" % ex)

p("=" * 60)
rig = unreal.load_asset("/Game/Characters/Rig/MMD/IKR_FBX_lanruo_Apose")
c = unreal.IKRigController.get_controller(rig)
p("IKRigController methods=%s" % [x for x in dir(c) if "bone" in x.lower() or "skeleton" in x.lower()])
for b in ("左肩", "肩_l", "nonexistent_bone_xyz"):
    try:
        t = c.get_ref_pose_transform_of_bone(b)
        r = t.get_editor_property("rotation")
        p("  ref_pose(%s)=(%.2f,%.2f,%.2f,%.2f)" % (b, r.x, r.y, r.z, r.w))
    except Exception as ex:
        p("  ref_pose(%s) EXC %r" % (b, ex))
write_report("_bone_api_probe_result.txt", "\n".join(L))

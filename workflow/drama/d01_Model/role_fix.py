# -*- coding: utf-8 -*-
"""02 role 修复：给缺前缀的 MESH/ARMATURE 对象补 CH- 前缀（幂等）。"""
import os
import sys

_HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import bpy  # noqa: E402

import common  # noqa: E402
from config.spec import NAMING_PREFIXES  # noqa: E402


def main():
    levels = []
    prefix_ok = tuple(NAMING_PREFIXES.values())
    renamed = []
    for o in bpy.data.objects:
        if o.type not in ("MESH", "ARMATURE"):
            continue
        if not o.name.startswith(prefix_ok):
            o.name = NAMING_PREFIXES["character"] + o.name
            renamed.append(o.name)
    levels.append(("role_rename", "PASS" if renamed else "PASS",
                   "补前缀 %d 个: %s" % (len(renamed), ", ".join(renamed[:5]))))
    bad = [o.name for o in bpy.data.objects
           if o.type in ("MESH", "ARMATURE")
           and not o.name.startswith(prefix_ok)]
    if bad:
        levels.append(("role_naming", "FAIL", "仍有缺前缀: %s" % ", ".join(bad[:5])))
    else:
        levels.append(("role_naming", "PASS", "命名前缀全部合规"))
    common.finish("02_role", levels, {"mode": "fix"}, suffix="fix")


if __name__ == "__main__":
    main()

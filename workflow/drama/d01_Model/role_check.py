# -*- coding: utf-8 -*-
"""02 role 检查：角色素材命名前缀与链接健康。

规则（对齐 drama/config/spec.py NAMING_PREFIXES）：
  场景中 MESH/ARMATURE 对象命名必须带前缀（CH-/SE-/LGHT-/CAM-/MUS-），
  缺前缀 FAIL；库文件断链 FAIL；无角色对象 WARN（QA 信号不阻断）。
"""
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
    chars = [o for o in bpy.data.objects
             if o.type in ("MESH", "ARMATURE") and o.name.startswith("CH-")]
    levels.append(("role_present", "PASS" if chars else "WARN",
                   "%d 个角色对象" % len(chars)))
    bad = [o.name for o in bpy.data.objects
           if o.type in ("MESH", "ARMATURE")
           and not o.name.startswith(prefix_ok)]
    if bad:
        levels.append(("role_naming", "FAIL",
                       "缺命名前缀: %s" % ", ".join(sorted(bad)[:5])))
    else:
        levels.append(("role_naming", "PASS", "命名前缀合规"))
    broken = [lib.filepath for lib in bpy.data.libraries
              if lib.filepath and not os.path.isfile(
                  common.abspath_in_blend(lib.filepath,
                                          library=lib.library or None))]
    if broken:
        levels.append(("role_links", "FAIL", "%d 断链库" % len(broken)))
    else:
        levels.append(("role_links", "PASS", "链接库无断链"))
    common.finish("02_role", levels, {"mode": "check"}, suffix="check")


if __name__ == "__main__":
    main()

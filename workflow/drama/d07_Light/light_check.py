# -*- coding: utf-8 -*-
"""06 light 检查：灯光与世界。

规则：≥1 盏灯 PASS/无灯 WARN（黑底设计显式化）；World 节点存在 PASS/缺 WARN。
"""
import os
import sys

_HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import bpy  # noqa: E402

import common  # noqa: E402


def main():
    levels = []
    sc = bpy.context.scene
    lights = [o for o in bpy.data.objects if o.type == "LIGHT"]
    levels.append(("light_present", "PASS" if lights else "WARN",
                   "%d 盏" % len(lights)))
    world = sc.world
    levels.append(("light_world", "PASS" if world and world.use_nodes else "WARN",
                   "World 节点存在" if world else "无 World（黑底需显式设计）"))
    common.finish("06_light", levels, {"mode": "check"}, suffix="check")


if __name__ == "__main__":
    main()

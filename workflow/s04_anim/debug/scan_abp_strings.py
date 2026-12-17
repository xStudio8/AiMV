# -*- coding: utf-8 -*-
"""扫描 ABP uasset 名字表: 找 IK 节点类名/属性名"""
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

import io
import os
import re

PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))),
    "Content", "Character", "LanYing", "Rig", "ABP_Post_LanYing.uasset")  # <工程>/Content/...
from mv_log import report_path
OUT = report_path("scan_abp_result.txt")

data = open(PATH, "rb").read()
# 提取可打印 ASCII 串
strings = re.findall(rb"[\x20-\x7e]{4,}", data)
names = sorted(set(s.decode("ascii", "ignore") for s in strings))

hits = [n for n in names if any(
    k.lower() in n.lower() for k in
    ("ik", "ccd", "leg", "foot", "solver", "constraint", "grant"))]

with io.open(OUT, "w", encoding="utf-8") as f:
    f.write("total names: %d\n" % len(names))
    f.write("--- IK/leg related ---\n")
    f.write("\n".join(hits))
print("[ScanABP] done, hits=%d" % len(hits))

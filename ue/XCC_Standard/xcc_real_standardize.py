# -*- coding: utf-8 -*-
"""兼容 shim：实现已迁到 Scripts/MV/tools/dcc_blender/xcc/xcc_real_standardize.py。

UE 侧文件只负责转发到 DCC 侧实现，不承载任何 DCC 运行时依赖。
"""
import os
import runpy
import sys

_MV = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_TARGET = os.path.join(_MV, "tools", "dcc_blender", "xcc", "xcc_real_standardize.py")


def main():
    if not os.path.isfile(_TARGET):
        raise RuntimeError("DCC 实现文件缺失: %s" % _TARGET)
    sys.argv[0] = _TARGET
    runpy.run_path(_TARGET, run_name="__main__")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

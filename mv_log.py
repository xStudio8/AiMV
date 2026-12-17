# -*- coding: utf-8 -*-
"""兼容 shim：实现已迁到 ue/log.py，保留一个发布周期。"""
import sys

from ue.log import *  # noqa: F401,F403

if __name__ == "__main__":
    print(report_path(sys.argv[1] if len(sys.argv) > 1 else "run.log", create=False))

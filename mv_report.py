# -*- coding: utf-8 -*-
"""兼容 shim：实现已迁到 ue/report.py，保留一个发布周期。"""
import sys

from ue.report import *  # noqa: F401,F403

if __name__ == "__main__":
    sys.exit(main())

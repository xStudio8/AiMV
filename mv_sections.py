# -*- coding: utf-8 -*-
"""兼容 shim：实现已迁到 contract/sections.py，保留一个发布周期。"""
from contract.sections import *  # noqa: F401,F403

if __name__ == "__main__":
    cli()

# -*- coding: utf-8 -*-
"""tools/build_episode.py — UE 内驱动 episode 契约解释器的一次性入口。

用途：UnrealEditor-Cmd -ExecutePythonScript= 本文件（UE Python 不走
__main__，故显式调用）。契约路径由环境变量 MV_EPISODE_JSON 或下方
默认值决定。完成打印 EPISODE_BUILD=OK/FAIL 供日志门禁判定。
"""
import os
import sys

MV = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.abspath(MV))

os.environ.setdefault("MV_EPISODE_JSON", "contract/examples/step1_ue5.json")

from ue import build_from_json as bfj  # noqa: E402

try:
    ep = bfj.load_episode()
    seq = bfj.build(ep)
    print("[EPISODE_BUILD] OK seq=%s shots=%d"
          % (ep["episode_id"], len(ep["shots"])))
    print("EPISODE_BUILD=OK")
except Exception as exc:
    print("[EPISODE_BUILD] FAIL: %r" % exc)
    print("EPISODE_BUILD=FAIL")
    raise

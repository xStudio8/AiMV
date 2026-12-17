# -*- coding: utf-8 -*-
"""逐首驱动 mv_pipeline_sections：每首歌一个 SEC 镜头序列。
每镜头复用同一相机动画(位置/旋转 transform 轨道)，焦距按该段 focal_mm 静态设定。
用法: 在 UE 编辑器 Python 里 exec 本文件, 或 UnrealEditor-Cmd -run=pythonscript -script=本文件 -- <sections.json>
"""
import os
import sys
import json

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.normpath(os.path.join(HERE, ".."))
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)
PIPELINES = os.path.normpath(os.path.join(TOOLS, "pipelines"))
if PIPELINES not in sys.path:
    sys.path.insert(0, PIPELINES)

import mv_paths  # noqa: E402
import mv_log  # noqa: E402
from mv_log import log  # noqa: E402


def find_sections_json():
    """按优先级返回今天要跑的 sections.json 列表。"""
    out = []
    song_root = os.path.normpath(os.path.join(TOOLS, "workflow", "s01_preprod", "examples"))
    for name in ("秦王破阵歌", "青云之恋", "最初的翅膀"):
        p = os.path.join(song_root, name + ".json")
        if os.path.isfile(p):
            out.append(p)
    return out


def run_one(json_path):
    from pipelines.sections import mv_pipeline_sections as mps
    # 隔离子进程环境: 直接调用其 main, 通过环境变量传递 json 路径
    os.environ["MV_SECTIONS_JSON"] = json_path
    log("[DRV] run_one: %s" % json_path)
    try:
        mps.main()
        return 0
    except SystemExit as e:
        return int(e.code or 0)
    except Exception as e:
        log("[DRV] EXC: %r" % (e,))
        return 3


def main():
    jsons = sys.argv[1:] or find_sections_json()
    log("[DRV] sections driver: %d song(s)" % len(jsons))
    results = {}
    for p in jsons:
        results[p] = run_one(p)
    for p, code in results.items():
        log("[DRV] RESULT: %s -> exit=%d" % (os.path.basename(p), code))
    bad = [p for p, c in results.items() if c != 0]
    log("[DRV] done, failed=%d" % len(bad))


if __name__ == "__main__":
    main()

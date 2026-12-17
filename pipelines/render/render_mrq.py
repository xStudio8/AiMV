# -*- coding: utf-8 -*-
"""MRQ 渲染薄封装：把作业委托给通用渲染器 acom/render_song.py。

模块功能：读 pipelines/render_jobs.json 列出/校验作业，拼装 argv 后调用通用渲染器；
UE 启动、分批渲染与 mux 全部由 render_song.py 负责，本模块只做转发。
"""
import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MV = os.path.dirname(os.path.dirname(HERE))
JOBS = os.path.join(os.path.dirname(HERE), "render_jobs.json")
RENDER_SONG = os.path.join(MV, "acom", "render_song.py")


def load_jobs():
    with open(JOBS, encoding="utf-8") as f:
        d = json.load(f)
    if d.get("schema") != "mv-render-jobs/v1" or not d.get("jobs"):
        raise ValueError("render_jobs.json 格式非法")
    return d["jobs"]


def build_argv(job, start=None, end=None):
    argv = [sys.executable, RENDER_SONG, "--jobs", JOBS, job]
    if start is not None:
        argv += ["--start", str(start)]
    if end is not None:
        argv += ["--end", str(end)]
    return argv


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("job", nargs="?", help="render_jobs.json 中的作业名")
    ap.add_argument("--list", action="store_true", help="列出作业")
    ap.add_argument("--dry", action="store_true", help="只打印计划（RS_DRY_RUN=1）")
    ap.add_argument("--start", type=int)
    ap.add_argument("--end", type=int)
    ns = ap.parse_args(argv)
    jobs = load_jobs()
    if ns.list:
        for name in jobs:
            print(name)
        return 0
    if not ns.job:
        ap.error("需要作业名（或用 --list）")
    if ns.job not in jobs:
        ap.error("未知渲染作业: %s" % ns.job)
    env = None
    if ns.dry:
        env = dict(os.environ, RS_DRY_RUN="1")
    return subprocess.call(build_argv(ns.job, ns.start, ns.end), env=env)


if __name__ == "__main__":
    raise SystemExit(main())

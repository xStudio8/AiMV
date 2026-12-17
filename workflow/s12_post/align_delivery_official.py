"""按官方（Sprite Fright）工程标准矫正 MV 主工程可机判项。

官方基线（Saved/MV/Log/probe_sf.log，2026-11-12）：
  view_transform=Filmic  look=None  display=sRGB
  file_format=PNG  color_mode=RGBA  unit=METRIC scale 1.0
  库全相对路径（//pro/...），内置资产有 warn_absolute_library.py 告警惯例

差异矫正项（6 个 mv_最初的声音_*.blend 全部一致偏离）：
  ① 视图变换 AgX + Medium High Contrast → Filmic + None（观感会变，重渲前先渲样张确认）
  ② 输出格式 AVIF/RGB → PNG/RGBA（帧序列中间产物带 Alpha，后期合成友好）
不碰项：
  - 30fps 交付契约与帧范围（官方 promo 的 24fps 是宣传图规格，不适用于 MV）
  - 单位已一致（METRIC / scale 1.0），无需改
  - 绝对路径外链的 Blender 内置节点资产（F:\\tool\\...）无法相对化，
    只统计告警——替换方案是把节点组 Append 进工程（readme.md §3 已登记）

用法：
  blender -b -noaudio --python Scripts/MV/workflow/s12_post/align_delivery_official.py -- \
      [--files f1,f2,...]   # 默认 6 个主工程（WuWa 缺失时标 MISSING）
"""
import argparse
import json
import os
import sys

import bpy

_HERE = os.path.dirname(os.path.abspath(__file__))
_SETUP = os.path.dirname(os.path.dirname(_HERE))
_PROJECT = os.path.dirname(os.path.dirname(_SETUP))
ROOT = os.path.join(_PROJECT, "MV", "pro")  # <工程>/MV/pro
DEFAULT_FILES = ["mv_最初的声音_%s.blend" % n
                 for n in ("SourMiku", "Nikki", "Naraka", "WuWa",
                           "HG_Abby", "SwordMaiden")]


def log(msg):
    print("[ALIGN] %s" % msg, flush=True)


def align_scene(sc, changes):
    r, vs = sc.render, sc.view_settings
    if vs.view_transform != "Filmic":
        changes["%s.view_transform" % sc.name] = [
            vs.view_transform, "Filmic"]
        vs.view_transform = "Filmic"
    if vs.look != "None":
        changes["%s.look" % sc.name] = [vs.look, "None"]
        vs.look = "None"
    if r.image_settings.file_format != "PNG":
        changes["%s.file_format" % sc.name] = [
            r.image_settings.file_format, "PNG"]
        r.image_settings.file_format = "PNG"
    if r.image_settings.color_mode != "RGBA":
        changes["%s.color_mode" % sc.name] = [
            r.image_settings.color_mode, "RGBA"]
        r.image_settings.color_mode = "RGBA"


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--files", default=",".join(DEFAULT_FILES))
    a = ap.parse_args(argv)

    summary = {}
    for f in [x.strip() for x in a.files.split(",") if x.strip()]:
        fp = os.path.join(ROOT, f)
        if not os.path.isfile(fp):
            summary[f] = "MISSING"
            continue
        bpy.ops.wm.open_mainfile(filepath=fp)
        changes = {}
        for sc in bpy.data.scenes:
            align_scene(sc, changes)
        abs_libs = sorted({l.filepath for l in bpy.data.libraries
                           if l.filepath and not l.filepath.startswith("//")})
        if changes:
            bpy.ops.wm.save_mainfile()
            log("SAVED %s changed=%s" % (f, json.dumps(changes, ensure_ascii=False)))
        else:
            log("SKIP %s 已对齐" % f)
        if abs_libs:
            log("WARN %s 绝对路径外链库 %d 个（内置节点资产，Append 方案见 readme §3）: %s"
                % (f, len(abs_libs), abs_libs[0]))
        summary[f] = {"changed": changes, "abs_libs": len(abs_libs),
                      "fps": bpy.context.scene.render.fps}
    print("[ALIGN-SUMMARY] " + json.dumps(summary, ensure_ascii=False))


main()

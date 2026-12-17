# -*- coding: utf-8 -*-
"""渲染预览驱动 v3 (完整编辑器会话 -ExecutePythonScript): 编辑器 MRQ 执行器出片。

依据记忆结论: -game 会话 Possessable 绑定不解析 ("No camera actor found"),
GUI/编辑器 MRQ 执行器最稳。作业组装镜像 Content/Python/mv_render_executor.py
(get_configuration + find_or_add_setting_by_class)。
Slate post-tick 轮询产物帧数, 齐/超时即退出编辑器。

环境变量:
  PREVIEW_START / PREVIEW_END  帧范围 (默认 2250-2370)
  PREVIEW_TICKET               输出子目录名 (默认 preview_<start>_<end>)
报告: Saved/MV/Log/<YYYYMMDD>/_render_preview_result.txt
"""
import os
import time
import datetime

import unreal
import render_config as RC
import render_mv

START = int(os.environ.get("PREVIEW_START", "2250"))
END = int(os.environ.get("PREVIEW_END", "2370"))
TICKET = os.environ.get("PREVIEW_TICKET", "preview_%d_%d" % (START, END))
OUT_DIR = os.path.join(render_mv.PROJECT_DIR, "Saved", "MV", "Render", TICKET)
SEQ_NAME = str(RC.SEQUENCER_PATH).rsplit("/", 1)[-1]
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import mv_log
LOG = mv_log.report_path("_render_preview_result.txt")
L = ["range=%d-%d out=%s" % (START, END, OUT_DIR)]


def report(msg):
    L.append(str(msg))
    unreal.log("[PREVIEW] %s" % msg)


def _write():
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        with open(LOG, "w", encoding="utf-8") as f:
            f.write("\n".join(L))
    except Exception as e:
        unreal.log("[PREVIEW] report err: %s" % e)


def _quit(handle=None):
    unreal.log("[PREVIEW] quitting editor")
    unreal.SystemLibrary.quit_editor()


def build_job(queue):
    seq = unreal.load_asset(RC.SEQUENCER_PATH)
    if seq is None:
        raise RuntimeError("missing sequence %s" % RC.SEQUENCER_PATH)
    job = queue.allocate_new_job(unreal.MoviePipelineExecutorJob)
    job.sequence = unreal.SoftObjectPath(RC.SEQUENCER_PATH)
    job.map = unreal.SoftObjectPath(RC.MAP_PATH)
    job.job_name = TICKET

    cfg = job.get_configuration()

    out = cfg.find_or_add_setting_by_class(unreal.MoviePipelineOutputSetting)
    out.output_resolution = unreal.IntPoint(RC.OUTPUT_WIDTH, RC.OUTPUT_HEIGHT)
    out.output_directory = unreal.DirectoryPath(OUT_DIR)
    out.file_name_format = "%s/%s.{frame_number}" % (SEQ_NAME, SEQ_NAME)
    out.use_custom_playback_range = True
    out.custom_start_frame = START
    out.custom_end_frame = END

    cfg.find_or_add_setting_by_class(unreal.MoviePipelineDeferredPassBase)
    cfg.find_or_add_setting_by_class(unreal.MoviePipelineImageSequenceOutput_PNG)

    aa = cfg.find_or_add_setting_by_class(unreal.MoviePipelineAntiAliasingSetting)
    aa.override_anti_aliasing = True
    aa.spatial_sample_count = 2  # 预览: 降采样加快出片

    cvars = cfg.find_or_add_setting_by_class(unreal.MoviePipelineConsoleVariableSetting)
    for name, value in render_mv.load_cvars_from_file(render_mv.CVARS_FILE) or []:
        cvars.add_or_update_console_variable(name, float(value))

    report("settings: range %d-%d res %dx%d png (editor executor)"
           % (START, END, RC.OUTPUT_WIDTH, RC.OUTPUT_HEIGHT))
    return job


def main():
    os.makedirs(os.path.join(OUT_DIR, SEQ_NAME), exist_ok=True)
    subsystem = unreal.get_editor_subsystem(unreal.MoviePipelineQueueSubsystem)
    queue = subsystem.get_queue()
    try:
        for old in list(queue.get_jobs()):
            queue.delete_job(old)
    except Exception as e:
        report("queue clear skip: %s" % e)
    build_job(queue)
    subsystem.render_queue(queue)
    report("render submitted, waiting...")

    expected = END - START + 1
    frames_dir = os.path.join(OUT_DIR, SEQ_NAME)
    state = {"t0": time.time(), "last": -1, "handle": None}

    def tick(dt):
        try:
            n = sum(1 for f in os.listdir(frames_dir) if f.endswith(".png"))
        except Exception:
            n = 0
        if n != state["last"] and n % 30 == 0:
            report("progress: %d/%d frames" % (n, expected))
            state["last"] = n
        if n >= expected:
            report("DONE: %d frames rendered" % n)
            _write()
            _quit(state["handle"])
        elif time.time() - state["t0"] > 900:
            report("TIMEOUT with %d frames" % n)
            _write()
            _quit(state["handle"])

    state["handle"] = unreal.register_slate_post_tick_callback(tick)


try:
    main()
except Exception as e:
    report("EXCEPTION: %r" % e)
    import traceback
    report(traceback.format_exc())
    _write()
    unreal.SystemLibrary.quit_editor()

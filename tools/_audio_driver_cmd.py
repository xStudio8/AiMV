# -*- coding: utf-8 -*-
"""命令行运行节拍驱动 (编辑器 commandlet -run=pythonscript):

  1. 加载 /Game/MV/Maps/MV_Stage (Actor 在位)
  2. 调 _audio_driver_editor.run() 写 Dust Scale / KeyLight Intensity 关键帧
  3. 保存关卡 + 报告 + 退出

报告: Saved/MV/Log/<YYYYMMDD>/_audio_driver_cmd_result.txt
"""
import os
import sys
import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import unreal
from mv_common import load_level, get_world, save_level
import _audio_driver_editor as AD

import mv_log
LOG = mv_log.report_path("_audio_driver_cmd_result.txt")
L = []


def report(msg):
    L.append(str(msg))
    unreal.log("[AUDIODRV-CMD] %s" % msg)


def _write():
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        with open(LOG, "w", encoding="utf-8") as f:
            f.write("\n".join(L))
    except Exception as e:
        unreal.log("[AUDIODRV-CMD] report err: %s" % e)


def main():
    report("load level MV_Stage")
    load_level("/Game/MV/Maps/MV_Stage")
    world = get_world()
    report("world=%s" % world.get_path_name())

    AD.run()
    report("audio driver run() done, saving level")
    save_level()
    report("level saved")
    _write()
    unreal.SystemLibrary.quit_editor()


try:
    main()
except Exception as e:
    report("EXCEPTION: %r" % e)
    import traceback
    report(traceback.format_exc())
    _write()
    unreal.SystemLibrary.quit_editor()

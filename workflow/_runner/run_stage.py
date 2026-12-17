# -*- coding: utf-8 -*-
"""UE 阶段步骤调度器入口。

参数用环境变量 MV_STAGE_ARGS (JSON 数组) 传入 —— UE 的 pythonscript commandlet
不转发 `--` 之后的命令行参数, 环境变量是唯一可靠通道。

用法 (UE commandlet):
  set MV_STAGE_ARGS=["--list"]
  set MV_STAGE_ARGS=["--step","D3","--action","validate"]
  UnrealEditor-Cmd.exe <proj> -run=pythonscript ^
    -script=Scripts/MV/workflow/_runner/run_stage.py -nullrhi -unattended -nopause
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_SETUP = os.path.dirname(os.path.dirname(_HERE))
if _SETUP not in sys.path:
    sys.path.insert(0, _SETUP)

import unreal  # noqa: E402

unreal.log("[ue_stage] step1 unreal ok")
import workflow._runner.core as core  # noqa: E402

unreal.log("[ue_stage] step2 core ok")
import importlib  # noqa: E402

_STAGE_MODS = [
    "workflow.s01_preprod.steps",
    "workflow.s02_model.steps",
    "workflow.s03_rig.steps",
    "workflow.s04_anim.steps",
    "workflow.s05_set.steps",
    "workflow.s06_pcg.steps",
    "workflow.s07_fx.steps",
    "pipelines.steps",
    "workflow.s08_light.steps",
    "workflow.s09_camera.steps",
    "workflow.s10_color.steps",
    "workflow.s11_render.steps",
    "workflow.s12_post.steps",
]
_FAILED = []
for _mod in _STAGE_MODS:
    try:
        importlib.import_module(_mod)
    except Exception as _e:  # 坏阶段：记 WARN，不炸 runner（dispatch 时报"未知步骤"）
        _FAILED.append(_mod)
        unreal.log_warning("[ue_stage] WARN stage load failed: %s (%r)" % (_mod, _e))
if _FAILED:
    unreal.log_warning("[ue_stage] %d stage(s) failed to load: %r" % (
        len(_FAILED), _FAILED))

unreal.log("[ue_stage] step3 steps ok: %r" % (core.ORDER,))
rc = core.dispatch()
unreal.log("[ue_stage] dispatch rc=%d" % rc)

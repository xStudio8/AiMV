# -*- coding: utf-8 -*-
"""无头场景优化: 隐藏 MV_Stage 内遗留/空白 Actor + 保存关卡。
隐藏清单 (审计判定, 不删除可恢复): 测试相机/测试角色/空白媒体墙。"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, os.path.dirname(HERE))

import unreal

from mv_common import load_level, get_world, save_level, log, set_tag, finish
from mv_log import write_report

HIDE_LABELS = [
    "MV_Cam", "MV_Cam1", "MV_Cam2", "MV_Cam3",
    "Fritia", "UE4Mannequin", "UE_Manny", "iva",
    "VirtualSetMediaInput1", "VirtualSetMediaInput2", "VirtualSetMediaInput3",
]
L = []


def p(m):
    L.append(str(m))
    unreal.log("[OPT] %s" % m)


set_tag("MVPipe_StageOptimize")
load_level("/Game/MV/Maps/MV_Stage")
world = get_world()

hidden, missed = [], []
for label in HIDE_LABELS:
    actor = None
    for a in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.Actor):
        if a.get_actor_label() == label:
            actor = a
            break
    if actor is None:
        missed.append(label)
        continue
    actor.set_actor_hidden_in_game(True)
    hidden.append(label)
p("hidden=%s" % hidden)
p("not-found=%s" % (missed or "无"))

save_level()
p("level saved")
write_report("StageOptimize_result.txt", "\n".join(L))
finish()

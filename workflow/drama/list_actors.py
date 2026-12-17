# -*- coding: utf-8 -*-
"""临时脚本：枚举关卡 Actor label（017-C baked 验收用）。"""
import unreal

unreal.log("[ActorList] === 关卡 Actor 清单 ===")
for actor in unreal.EditorLevelLibrary.get_all_level_actors():
    label = actor.get_actor_label()
    cls = actor.get_class().get_name()
    unreal.log("[ActorList] %s (%s)" % (label, cls))
unreal.log("[ActorList] === 共 %d 个 ===" %
           len(unreal.EditorLevelLibrary.get_all_level_actors()))

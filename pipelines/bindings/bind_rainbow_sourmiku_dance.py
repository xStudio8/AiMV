# -*- coding: utf-8 -*-
"""《彩虹节拍》：把项目已有的真实 SourMiku 舞蹈绑到渲染主序列。

模块功能：只绑定「磁盘上确实存在」的资产：
  角色 = MV_Stage 里的 SourMiku_Dancer（网格 /Game/MV/_AnimProbe2/SourMiku_Dance_0060-5516）
  舞蹈 = /Game/MV/_AnimProbe2/SourMiku_Dance_0060-5516_Anim（181.87s，同骨架）
  主序列 = /Game/MV/Sequences/彩虹节拍/MV_Master_Fritia
  全片 6426 帧（214.2s），play_rate=181.8667/214.2 让舞蹈铺满全片。

必须在 GUI 编辑器的 Python 控制台执行（commandlet 会话无法解析 possessable，
只在同会话创建并保存的绑定才能被 -game/MRQ 渲染解析）。执行后保存序列与关卡，
报告落 Saved/MV/<date>/misc/bind_rainbow_sourmiku_dance.json。
"""
import json
import os
import time

import unreal

SEQ = "/Game/MV/Sequences/彩虹节拍/MV_Master_Fritia.MV_Master_Fritia"
LEVEL = "/Game/MV/Maps/MV_Stage"
ACTOR = "SourMiku_Dancer"
ANIM = "/Game/MV/_AnimProbe2/SourMiku_Dance_0060-5516_Anim"
TOTAL = 6426
PLAY_RATE = 181.86666870117188 / 214.2

SEQX = unreal.MovieSceneSequenceExtensions
TRKX = unreal.MovieSceneTrackExtensions

PROJ = unreal.Paths.project_dir()
OUT = os.path.join(PROJ, "Saved", "MV", "bind_rainbow_sourmiku_dance.json")

unreal.EditorLevelLibrary.load_level(LEVEL)
world = unreal.EditorLevelLibrary.get_editor_world()
actor = None
for a in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.Actor):
    if a.get_actor_label() == ACTOR:
        actor = a
        break
if actor is None:
    raise RuntimeError("关卡里没有 actor: %s" % ACTOR)

anim = unreal.load_asset(ANIM)
seq = unreal.load_asset(SEQ)
if anim is None or seq is None:
    raise RuntimeError("资产不存在: anim=%s seq=%s" % (anim, seq))

# 幂等：同名绑定复用；同名动画轨先清空
binding = None
for b in SEQX.get_bindings(seq):
    if b.get_name() == ACTOR:
        binding = b
        break
if binding is None:
    binding = SEQX.add_possessable(seq, actor)
    try:
        binding.set_name(ACTOR)
    except Exception:
        pass

for t in list(binding.get_tracks()):
    if isinstance(t, unreal.MovieSceneSkeletalAnimationTrack):
        for s in list(TRKX.get_sections(t)):
            TRKX.remove_section(t, s)

track = None
for t in binding.get_tracks():
    if isinstance(t, unreal.MovieSceneSkeletalAnimationTrack):
        track = t
        break
if track is None:
    track = binding.add_track(unreal.MovieSceneSkeletalAnimationTrack)

sec = track.add_section()
unreal.MovieSceneSectionExtensions.set_range(sec, 0, TOTAL)
params = sec.get_editor_property("params")
params.set_editor_property("animation", anim)
params.set_editor_property("play_rate", PLAY_RATE)
sec.set_editor_property("params", params)

seq_saved = bool(unreal.EditorAssetLibrary.save_asset(SEQ))
lvl_saved = bool(unreal.EditorLevelLibrary.save_current_level())

doc = {"seq": SEQ, "actor": ACTOR, "anim": ANIM,
       "frame_range": [0, TOTAL], "play_rate": round(PLAY_RATE, 5),
       "seq_saved": seq_saved, "level_saved": lvl_saved,
       "verdict": "PASS" if seq_saved and lvl_saved else "FAIL",
       "generated_at": time.strftime("%Y-%m-%d %H:%M:%S")}
with open(OUT, "w", encoding="utf-8") as f:
    json.dump(doc, f, ensure_ascii=False, indent=2)
print("[BIND] %s -> %s" % (doc["verdict"], OUT))

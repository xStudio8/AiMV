# -*- coding: utf-8 -*-
"""商业级优化批处理驱动 (编辑器会话 -ExecutePythonScript 一次性执行):

  1. 管线状态检查 (check_song 等价: 资产在位 / SEC 骨架 / 灯光绑定)
  2. P1 相机分镜 (节拍快切 + 推近)  —— _camera_shots_editor.run()
  3. PP 电影感调优 (GlobalPostProcessVolume: 暗角/对比/bloom/曝光)
  4. C1 Niagara 氛围特效: P_Ambient_Dust 复用入场景 (复用 StarterContent, 免重建)
  5. 全部落盘 + 回读验证报告 + 退出

报告: Saved/MV/Log/<YYYYMMDD>/_mv_polish_result.txt
"""
import os
import sys
import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import unreal
import mv_paths as P
from mv_common import load_level, get_world, save_level
import _camera_shots_editor as CS

SEQX = unreal.MovieSceneSequenceExtensions
TRKX = unreal.MovieSceneTrackExtensions
import mv_log
REPORT = mv_log.report_path("_mv_polish_result.txt")
L = []


def report(msg):
    L.append(str(msg))
    unreal.log("[POLISH] %s" % msg)


def find_label(world, label):
    for a in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.Actor):
        if a.get_actor_label() == label:
            return a
    return None


def tune_post_process(world):
    """PP 电影感: 暗角 + 对比 + 轻 bloom + 固定曝光 (核显适配, 不开重特效)。"""
    ok = 0
    for label in ("GlobalPostProcessVolume", "MV_PostProcess"):
        actor = find_label(world, label)
        if actor is None:
            continue
        try:
            comp = actor.get_editor_property("root_component")
            settings = actor.get_editor_property("settings")
            tweaks = (
                ("auto_exposure_bias", 0.3),
                ("vignette_intensity", 0.4),
                ("film_slope", 0.9),
                ("film_shoulder", 0.8),
                ("bloom_intensity", 0.6),
                ("scene_color_tint", unreal.LinearColor(1.0, 0.98, 0.95, 1.0)),
            )
            n_done = 0
            for prop, val in tweaks:
                try:
                    settings.set_editor_property(prop, val)
                    settings.set_editor_property("override_" + prop, True)
                    n_done += 1
                except Exception as e:
                    report("PP %s.%s skip: %s" % (label, prop, e))
            actor.set_editor_property("settings", settings)
            ok += 1
            report("PP tuned: %s (%d/%d props)" % (label, n_done, len(tweaks)))
        except Exception as e:
            report("PP %s err: %s" % (label, e))
    return ok


def spawn_dust(world):
    """氛围尘埃: 复用 StarterContent P_Ambient_Dust, 舞台中央铺一层。幂等按 label。"""
    label = "MV_AtmosDust"
    existing = find_label(world, label)
    if existing is not None:
        report("dust exists: %s" % label)
        return True
    try:
        sys_cls = unreal.NiagaraSystem.load_asset(
            "/Game/StarterContent/Particles/P_Ambient_Dust") \
            if hasattr(unreal.NiagaraSystem, "load_asset") else None
    except Exception:
        sys_cls = None
    asset = unreal.load_asset("/Game/StarterContent/Particles/P_Ambient_Dust")
    if asset is None:
        report("dust asset missing (StarterContent 未装), 跳过")
        return False
    try:
        actor = unreal.EditorLevelLibrary.spawn_actor_from_object(
            asset, unreal.Vector(0, 0, 120))
    except Exception:
        actor = unreal.EditorLevelLibrary.spawn_actor_from_class(
            unreal.NiagaraActor, unreal.Vector(0, 0, 120))
        try:
            comp = actor.get_editor_property("root_component") or \
                actor.get_editor_property("niagara_component")
            comp.set_editor_property("asset", asset)
        except Exception as e:
            report("dust attach err: %s" % e)
            return False
    actor.set_actor_label(label)
    try:
        comp = actor.get_editor_property("root_component")
        comp.set_editor_property("scale", unreal.Vector(3.0, 3.0, 1.0))
    except Exception:
        pass
    report("dust spawned: %s @stage center (scale 3x)" % label)
    return True


def verify(sec_ids):
    """回读: 每段 CameraCut 段数 + transform 轨在位。"""
    for sid in sec_ids:
        seq = unreal.EditorAssetLibrary.load_asset(P.section_seq_game(sid))
        if seq is None:
            report("VERIFY MISSING SEC_%s" % sid)
            continue
        cuts = SEQX.find_tracks_by_type(seq, unreal.MovieSceneCameraCutTrack)
        n_cuts = len(TRKX.get_sections(cuts[0])) if cuts else 0
        n_xform = 0
        for b in SEQX.get_bindings(seq):
            for t in b.get_tracks():
                if t.get_class().get_name() == "MovieScene3DTransformTrack":
                    n_xform += 1
        report("VERIFY SEC_%s: cuts=%d xform_bindings=%d" % (sid, n_cuts, n_xform))


def main():
    load_level("/Game/MV/Maps/MV_Stage")
    world = get_world()
    report("world=%s" % world.get_path_name())

    with open(P.SECTIONS_JSON, "r", encoding="utf-8") as f:
        import json
        d = json.load(f)
    sec_ids = [s["id"] for s in d["sections"]]

    report("--- 1. camera shots ---")
    cs_ok = CS.run(report_path=None)

    report("--- 2. post process ---")
    tune_post_process(world)

    report("--- 3. atmosphere dust ---")
    dust_ok = spawn_dust(world)

    report("--- 4. verify & save ---")
    verify(sec_ids)
    report("save_level=%s" % save_level())

    os.makedirs(os.path.dirname(REPORT), exist_ok=True)
    with open(REPORT, "w", encoding="utf-8") as f:
        f.write("\n".join(L))
    unreal.log("[POLISH] report=%s" % REPORT)
    unreal.log("[POLISH] done, quitting")
    unreal.SystemLibrary.quit_editor()


main()

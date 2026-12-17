# -*- coding: utf-8 -*-
"""MV 管线 S3 · 段落内容填充: 把 SEC_<id> 空骨架填成可用分镜片段。

设计约定（舞蹈与时间序列独立）:
  - SEC_<id> 序列只控制 相机(Camera Cut) + 灯光(色温/强度按段 light 属性)
  - 角色动画由模型自身动画系统 (AnimInstance/ABP) 独立驱动, 不进 Sequencer
  - 各段相机机位/灯光由 sections.json 指定 (cam / light 字段)

步骤:
  load MV_Stage -> spawn stage actors -> fill section sequences
  -> save level + section sequences

幂等: 重跑清旧绑定/旧 CameraCut 重建。失败不落盘: 全部步骤 OK 才 save。
运行: UnrealEditor-Cmd.exe <uproject> -run=pythonscript -script="<本文件>"
      -- --json <sections.json>  [-nullrhi -unattended -nopause]
报告: Saved/MV/Log/<YYYYMMDD>/MVPipe_SectionsFill_result.txt
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MV_ROOT = os.path.dirname(os.path.dirname(HERE))
if MV_ROOT not in sys.path:
    sys.path.insert(0, MV_ROOT)

import unreal

from mv_common import (SEQX, TRKX, env_check, load_level, get_world, save_level,
                       spawn_character, verify_assets, log, step, finish, set_tag,
                       record_error, find_actor, steps_failed,
                       find_or_spawn_camera, possess_binding)
from mv_sections import (load, validate, to_frames, section_seq_path, section_seq_name,
                         section_length_frames, split_shots)
from mv_paths import scene

from workflow.s05_set.build import _load_stage  # noqa: E402
from workflow.s08_light.build import apply_light  # noqa: E402
from workflow.s09_camera.build import (CAMERA_ACTORS, _add_cut, _camera_cut_track,
                                     plan_section_shots)  # noqa: E402

# ============ 配置区 ============
CONFIG = {
    "MV_NAME": "彩虹节拍",
    "CHAR_MESH": "/Game/Characters/NPR/LanRuo/lanruo_Apose",
    "MUSIC": "/Game/MV/Music/彩虹节拍音频",
    "FPS": 30,
    # 舞台地图走 mv_paths.SCENES["stage"] (setup_mv_project 建的正式地图, 含 MV_Cam_* 预设)
    "ACTOR_LABEL": "LanRuo",
    "SPAWN_LOC": (0.0, 0.0, 0.0),
    "SPAWN_YAW": 0.0,
}

REQUIRED = ("CHAR_MESH", "MUSIC")
OPTIONAL = ()


# ============ 职责分工 (P1-1/P1-3) ============
# 本无头填充脚本 (mv_pipeline_sections_fill._fill_sections) 负责:
#   节拍级多镜头 CameraCut —— 按拍点把每个 SEC_* 切成若干镜头子段,
#   各子段绑定轮转机位的 Possessable (仅绑定, 不写 Transform)。
# 编辑器脚本 (tools/_camera_shots_editor.py) 负责:
#   每镜头 Transform/dolly 运镜关键帧 —— 无头会话创建的 Possessable 在
#   编辑器会话内不解析目标 Actor (已知限制), 运镜必须在编辑器内做。
# 两边共用 mv_sections.split_shots 保证切分方案一致。


# ============ 步骤实现 ============


@step("spawn stage actors")
def _spawn_actors(cfg):
    actor = find_actor(cfg)
    if actor is None:
        actor = spawn_character(cfg)
    cfg["_actor"] = actor
    cfg["_cams"] = {n: find_or_spawn_camera(n) for n in CAMERA_ACTORS}


def clear_character_bindings(seq, char_label="LanRuo"):
    """清掉旧角色绑定及其全部轨道 (舞蹈独立后 SEC_* 不再绑角色)。"""
    for b in list(SEQX.get_bindings(seq)):
        if b.get_name() == char_label:
            for t in list(b.get_tracks()):
                b.remove_track(t)
            try:
                SEQX.remove_binding(seq, b)
            except Exception:
                try:
                    unreal.MovieSceneSequenceExtensions.remove_possessable(seq, b)
                except Exception:
                    pass
            log("cleared old character binding: %s" % char_label)


@step("fill section sequences")
def _fill_sections(cfg, d):
    """对每个 section: 清旧角色绑定 -> 按拍点切多镜头 -> 各镜头 CameraCut 绑轮转机位。

    P1-1/P1-3 节拍级多镜头: 用 split_shots 把 SEC_* 内部时间轴 (0..length,
    本地相对帧) 切成若干镜头子段, warm=4 拍/镜 / neutral=8 拍/镜 /
    cold=整段单镜, 机位轮转 Wide→Close→Side→High。

    职责分工: 本函数只做 CameraCut + 机位 Possessable 绑定 (无头 Possessable
    不解析是已知限制); Transform/dolly 运镜轨由编辑器脚本
    tools/_camera_shots_editor.py 负责, 两边共用 split_shots 保持一致。

    SEC_* 是独立 LevelSequence, 由 master 的 SubTrack 引用; 内部时间轴从 0
    开始, 长度 = master 上该段 section 长度。用整曲绝对帧会全部落在播放范围
    之外, 在编辑器里看到的就是空白序列。
    """
    f_by_id = {sid: (st, en) for sid, st, en in to_frames(d)}
    fps = int(d["fps"])
    bpm = float(d.get("bpm") or 120.0)
    beats_info = d.get("beats") or {}
    beats = beats_info.get("beats") if isinstance(beats_info, dict) else None
    log("shots plan: bpm=%s beat=%.1f frames beats_src=%s" % (
        bpm, fps * 60.0 / bpm if bpm > 0 else 0.0,
        "sections.json" if beats else "uniform-grid"))
    for sec in d["sections"]:
        st, en = f_by_id[sec["id"]]
        length = section_length_frames(d, st, en)
        seq = unreal.EditorAssetLibrary.load_asset(
            section_seq_path(cfg["MV_NAME"], sec["id"]))
        if seq is None:
            raise RuntimeError("SEC missing: %s" % section_seq_name(cfg["MV_NAME"], sec["id"]))
        clear_character_bindings(seq)
        SEQX.set_playback_start(seq, 0)
        SEQX.set_playback_end(seq, length)
        plan = plan_section_shots(sec, length, fps, bpm, beats=beats)
        # 先为所有镜头涉及的机位建/复用 Possessable, 再统一清一次
        # CameraCut 轨 + 循环加子段 (add_camera_cut_section 每次清全轨, 不适用多子段)。
        bindings = {}
        for _, _, cam_name in plan:
            if cam_name not in bindings:
                cam = cfg["_cams"].get(cam_name) or cfg["_cams"][CAMERA_ACTORS[0]]
                bindings[cam_name] = possess_binding(seq, cam, cam_name)
        track = _camera_cut_track(seq)
        for f0, f1, cam_name in plan:
            _add_cut(track, seq, bindings[cam_name], f0, f1)
        log("SEC_%s(%s): %d shot(s) [%s]" % (
            sec["id"], sec.get("light"), len(plan),
            " | ".join("%s %d-%d" % (c, a, b) for a, b, c in plan)))
        _e = sec.get("energy")
        # 刻度换算: sections.json 契约 [1,5] -> light_presets.json 区间 [1,10]
        apply_light(sec, energy=_e * 2 if _e is not None else None)


# ============ 离线单测 ============

def _selftest():
    """纯逻辑自测 (P1-1/P1-3 切分方案, 不依赖 unreal/不落盘)。

    需先注入 fake unreal 模块再导入本文件, 运行:
      python -c "import sys,types;u=types.ModuleType('unreal');[setattr(u,n,type(n,(),{})) for n in ('MovieSceneSequenceExtensions','MovieSceneTrackExtensions','MovieSceneCameraCutTrack','MovieSceneSectionExtensions','MovieScene3DTransformTrack','MovieSceneScriptingDoubleChannel','CineCameraActor','Vector','Rotator','SpotLight','Actor')];sys.modules['unreal']=u;import runpy;sys.argv=['x','--selftest'];runpy.run_path(r'Scripts/MV/pipelines/sections/mv_pipeline_sections_fill.py',run_name='__main__')"
    (在工程根目录执行; sections 源在 workflow/s01_preprod 下)
    """
    import json
    sys.path.insert(0, os.path.join(MV_ROOT, "workflow", "s01_preprod"))
    import suno_parse
    with open(os.path.join(MV_ROOT, "workflow", "s01_preprod", "examples", "sections.json"),
              encoding="utf-8") as f:
        d = json.load(f)
    suno_parse.attach_beats(d)  # 附加可选 "beats.beats" 拍点 (bpm=120)
    f_by_id = {sid: (st, en) for sid, st, en in to_frames(d)}
    fps = int(d["fps"])
    bpm = float(d["bpm"])
    beats = (d.get("beats") or {}).get("beats")

    def plan(sec):
        return plan_section_shots(sec, section_length_frames(d, *f_by_id[sec["id"]]),
                                  fps, bpm, beats=beats)

    fails = []

    def check(cond, msg):
        print(("PASS  " if cond else "FAIL  ") + msg)
        if not cond:
            fails.append(msg)

    c1 = plan({"id": "Chorus1", "start": 75.0, "end": 110.0,
               "cam": "MV_Cam_Wide", "light": "warm"})
    check(len(c1) == 18, "Chorus1 -> 18 shots (got %d)" % len(c1))
    check(all(round(b - a) == 60 for a, b, _ in c1[:-1]),
          "Chorus1 first 17 shots == 60 frames each")
    check(round(c1[-1][1] - c1[-1][0]) == 1058 - 17 * 60,
          "Chorus1 last shot = 38-frame remainder")
    check(c1[0][0] == 0 and c1[-1][1] == 1058, "Chorus1 spans 0..1058 local frames")
    check([c for _, _, c in c1] == [CAMERA_ACTORS[i % 4] for i in range(18)],
          "Chorus1 cam rotation Wide/Close/Side/High")

    v1 = plan({"id": "Verse1", "start": 15.0, "end": 50.0,
               "cam": "MV_Cam_Side", "light": "neutral"})
    check(len(v1) == 9, "Verse1 (neutral) -> 9 shots (got %d)" % len(v1))
    check(all(round(b - a) == 120 for a, b, _ in v1[:-1]),
          "Verse1 first 8 shots == 120 frames")

    i0 = plan({"id": "Intro", "start": 0.0, "end": 15.0,
               "cam": "MV_Cam_Wide", "light": "cold"})
    check(len(i0) == 1 and i0[0] == (0, 450, "MV_Cam_Wide"),
          "Intro (cold) -> single shot 0..450 on sec cam")

    check(plan({"id": "Chorus1", "start": 75.0, "end": 110.0,
                "cam": "MV_Cam_Wide", "light": "warm"}) == c1,
          "plan_section_shots deterministic (幂等)")
    p_nb = plan_section_shots({"id": "Chorus1", "start": 75.0, "end": 110.0,
                               "light": "warm"}, 1058, fps, bpm, beats=None)
    check(len(p_nb) == 18, "no beats -> uniform grid fallback, still 18 shots")

    print("%s" % ("ALL CHECKS PASSED" if not fails else "%d FAILURES" % len(fails)))
    return not fails


# ============ 入口 ============

def main():
    if "--selftest" in sys.argv:
        import argparse
        ap = argparse.ArgumentParser()
        ap.add_argument("--selftest", action="store_true",
                        help="纯逻辑自测 (不进 UE, 需先注入 fake unreal 模块)")
        ap.parse_args()
        raise SystemExit(0 if _selftest() else 1)

    set_tag("MVPipe_SectionsFill")
    min_gb = float(os.environ.get("MV_MIN_COMMIT_GB", "8.0"))
    if not env_check(min_avail_commit_gb=min_gb):
        # 中止也要留 FAIL 报告: 空 RESULTS 的 finish() 会把中止写成 PASS
        record_error(RuntimeError("env_check: 可用提交内存不足 %.1f GB" % min_gb))
        finish()
        raise SystemExit(2)

    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", default=os.path.normpath(os.path.join(
        MV_ROOT, "workflow", "s01_preprod", "examples", "sections.json")))
    ap.add_argument("--dry", action="store_true", help="填充但不保存")
    ns = ap.parse_args()

    cfg = dict(CONFIG)
    d = load(ns.json)
    errs = validate(d)
    if errs:
        log("VALIDATION FAILED")
        for e in errs:
            log("  - " + e)
        # 校验失败也要落 FAIL 报告, 不能让空 RESULTS 的 finish() 冒充 PASS
        record_error(RuntimeError("sections.json 校验失败: %s" % "; ".join(errs)))
        finish()
        raise SystemExit(1)
    cfg["FPS"] = int(d["fps"])
    log("=" * 60)
    log("S3 sections fill: %s | %d section(s)" % (d["song"], len(d["sections"])))

    verify_assets(cfg, REQUIRED, OPTIONAL)
    if steps_failed():
        return finish()
    _load_stage(cfg)
    if steps_failed():
        return finish()
    _spawn_actors(cfg)
    if steps_failed():
        return finish()
    _fill_sections(cfg, d)
    if steps_failed():
        return finish()

    if ns.dry:
        log("DRY run: skip save")
    else:
        save_level()
        unreal.EditorAssetLibrary.save_directory(
            "/Game/MV/Sequences/%s" % cfg["MV_NAME"], only_if_is_dirty=True)
        unreal.EditorLoadingAndSavingUtils.save_dirty_packages(True, True)
        log("saved level + section sequences")
    ok = finish()
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:
        try:
            record_error(e)
            finish()
        except Exception:
            pass
        raise

# -*- coding: utf-8 -*-
"""MV 管线 · UE 原生模型工作流 (UE 模型 + 内置动作 → 音乐MV)

解耦契约:
  · 模型: 任意 UE SkeletalMesh(Mannequin / 任意 UE 原生骨骼网格)
  · 舞蹈: 内置动画(同骨架直接用; 不同骨架先经 IKRetargeter 重定向)
  → 换 CHAR_MESH 即换模型, 换 DANCE_ANIMS 即换舞蹈, 任意组合

重定向:
  - SOURCE_MESH 与 CHAR_MESH 同骨架 → 直接使用, 零重定向
  - 不同骨架 → 需提供 RTARGETER(编辑器手工建好骨链), 脚本批量重定向
"""

import unreal

from mv_common import (SEQX, TRKX, add_music_track, align_length, bind_character,
                       ensure_master, finish, get_world, load_asset_safe, load_level,
                       log, save_all, spawn_character, step, steps_failed,
                       verify_assets)
from mv_paths import scene

from pipelines.build import _music_step  # noqa: E402
from workflow.s09_camera.build import _key_transform_shot  # noqa: E402
from workflow.s04_anim.build import retarget_anims  # noqa: E402
from workflow.s08_light.build import setup_lighting  # noqa: E402
from workflow.s09_camera.build import setup_cameras  # noqa: E402


REQUIRED = ("CHAR_MESH", "DANCE_ANIMS")
OPTIONAL = ("MUSIC", "SOURCE_MESH", "RTARGETER")


@step("compose dance timeline")
def compose_anims(cfg, seq, binding, total):
    anims = cfg["DANCE_ANIMS"]
    track = binding.add_track(unreal.MovieSceneSkeletalAnimationTrack)
    try:
        TRKX.set_display_name(track, "Dance")
    except Exception:
        pass
    from mv_common import set_range
    # 舞蹈轨同轨不允许重叠 section, 故舞蹈为硬切; CROSSFADE_FRAMES 作用于相机剪辑轨
    # (见 setup_cameras 的交叠实现), 真溶解由 S3 后处理遮罩完成。
    xf = max(0, int(cfg.get("CROSSFADE_FRAMES", 0)))
    if xf:
        log("INFO: CROSSFADE_FRAMES=%d 作用于相机剪辑轨交叠(见 setup_cameras); "
            "舞蹈轨为硬切, 真溶解由 S3 后处理实现" % xf)
    frame = 0
    n = 0
    rounds = 0
    while True:
        for p in anims:
            if frame >= total:
                break
            anim = load_asset_safe(p, "舞蹈动画")
            sec = track.add_section()
            dur = int(round(float(anim.get_editor_property("sequence_length")) * cfg["FPS"]))
            set_range(sec, frame, min(frame + dur, total))  # 夹紧末段, 防越界显示
            params = sec.get_editor_property("params")
            params.set_editor_property("animation", anim)
            sec.set_editor_property("params", params)
            if sec.get_editor_property("params").get_editor_property("animation") is None:
                raise RuntimeError("attach anim failed: %s" % p)
            n += 1
            frame += dur
        rounds += 1
        if frame >= total or not cfg.get("LOOP_FILL", True) or rounds > 50:
            break
    log("dance timeline: %d sections to frame %d/%d (hard cut)" % (n, frame, total))
    return True


def run(cfg):
    """UE 原生管线入口。cfg 键见 mv_pipeline.py CONFIG_UE。
    任一步骤失败即跳过后续且不落盘; finish() 保证报告必写。"""
    from mv_common import set_tag
    set_tag("MVPipe_UE")
    log("=" * 60)
    log("MV UE-native pipeline start: %s" % cfg["MV_NAME"])
    try:
        verify_assets(cfg, REQUIRED, OPTIONAL)
        if steps_failed():
            return finish()
        if not load_level(cfg.get("STAGE_MAP") or scene("stage")):
            raise RuntimeError("load stage failed")
        cfg["DANCE_ANIMS"] = retarget_anims(cfg)
        if steps_failed():
            log("重定向失败, 跳过后续")
            return finish()
        actor = spawn_character(cfg)
        seq = ensure_master(cfg)
        # 可重复运行: 清旧轨重建
        for b in SEQX.get_bindings(seq):
            for t in list(b.get_tracks()):
                b.remove_track(t)
        for tt in (unreal.MovieSceneCameraCutTrack, unreal.MovieSceneAudioTrack,
                   unreal.MovieScene3DTransformTrack):
            for t in SEQX.find_tracks_by_type(seq, tt):
                SEQX.remove_track(seq, t)
        has_music = align_length(cfg, seq)
        total = SEQX.get_playback_end(seq) if has_music else int(cfg.get("DEFAULT_TOTAL_FRAMES", 3600))
        if not has_music:
            SEQX.set_playback_start(seq, 0)
            SEQX.set_playback_end(seq, total)
        binding = bind_character(cfg, seq, actor)
        compose_anims(cfg, seq, binding, total)
        if steps_failed():
            log("舞蹈编排失败, 跳过相机/音乐/灯光/保存")
            return finish()
        setup_cameras(cfg, seq, total)
        _music_step(cfg, seq)
        setup_lighting(cfg)
        if steps_failed():
            return finish()
        save_all(cfg)
    except Exception as e:
        from mv_common import record_error
        record_error(e)
    return finish()

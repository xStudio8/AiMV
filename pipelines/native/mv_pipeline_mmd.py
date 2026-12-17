# -*- coding: utf-8 -*-
"""MV 管线 · Blender FBX 模型工作流 (模型 + 离线重定向动画 → 音乐MV)

分层复用:
  UE 内置 GASP 动画 → Retargeted_GASP(MMD 标准骨架)
                    → Retargeted_GASP_To_FBX(新 FBX 模型骨架)
                    → Sequencer 动画轨直接播放

契约:
  · DANCE_ANIM 与 CHAR_MESH 必须绑同一个 Skeleton (bind_anims 会强校验)
  · 重定向在离线脚本里做完, 运行时不需要 ABP_Post 的 Retarget Pose From Mesh
  · ABP_POST 可选; 配了只挂 PostProcess 槽位, 不接管 animation_mode,
    否则 ANIMATION_SINGLE_NODE 会挡住 Sequencer 动画轨
"""

import unreal

from mv_common import (SEQX, TRKX, add_anim_track, align_length, add_music_track,
                       bind_character, clear_anim_tracks, ensure_master, finish,
                       load_asset_safe, load_level, log, save_all, spawn_character,
                       step, steps_failed, verify_assets)
from mv_paths import scene


def attach_abp(cfg, actor):
    """可选: ABP_Post 只挂 PostProcessAnimBlueprint 槽位(挂网格资产上, 持久化)。

    - 绝不改 animation_mode: ANIMATION_SINGLE_NODE 会挡住 Sequencer 动画轨
    - 兼容性保护: ABP 编译目标骨架 != 网格骨架 时跳过挂载
    """
    asset_path = cfg.get("ABP_POST")
    if not asset_path:
        log("no ABP_POST configured, skip (Sequencer 动画轨直接驱动模型)")
        return True
    obj_name = asset_path.rsplit("/", 1)[-1]
    gen_cls = unreal.load_object(None, "%s.%s_C" % (asset_path, obj_name))
    if gen_cls is None:
        raise RuntimeError("cannot load ABP generated class: %s_C" % asset_path)
    mesh = unreal.EditorAssetLibrary.load_asset(cfg["CHAR_MESH"])
    # ABP 目标骨架 vs 网格骨架
    abp_skel, mesh_skel = None, None
    try:
        abp_asset = unreal.load_asset(asset_path)
        v = abp_asset.get_editor_property("target_skeleton") if abp_asset else None
        if v:
            abp_skel = v.get_path_name()
    except Exception:
        pass
    try:
        ms = mesh.get_editor_property("skeleton")
        mesh_skel = ms.get_path_name() if ms else None
    except Exception:
        pass
    log("[abp-compat] abp_target=%s | mesh_skel=%s" % (abp_skel, mesh_skel))
    if abp_skel is None or mesh_skel is None:
        log("WARN: 无法校验 ABP 兼容性 (骨架属性读取失败), 谨慎放行挂载 (赋值失败会降级跳过)")
    elif abp_skel != mesh_skel:
        log("WARN: ABP 目标骨架与网格骨架不匹配, 跳过挂载 (舞蹈按同名骨直接驱动)")
        return True
    for comp in actor.get_components_by_class(unreal.SkeletalMeshComponent):
        comp_mesh = comp.get_editor_property("skeletal_mesh_asset") or comp.get_editor_property("skeletal_mesh")
        if comp_mesh is None:
            # 组件网格缺失时兜底: 从 CHAR_MESH 加载并挂上
            comp_mesh = unreal.EditorAssetLibrary.load_asset(cfg["CHAR_MESH"])
            for prop in ("skeletal_mesh_asset", "skeletal_mesh"):
                try:
                    comp.set_editor_property(prop, comp_mesh)
                    break
                except Exception:
                    continue
            log("component mesh was empty, attached %s" % comp_mesh.get_name())
        pp_ok = False
        try:
            cur = comp_mesh.get_editor_property("post_process_anim_blueprint")
            pp_ok = cur is not None and cur.get_name() == gen_cls.get_name()
        except Exception:
            pass
        if not pp_ok:
            try:
                comp_mesh.set_editor_property("post_process_anim_blueprint", gen_cls)
                unreal.EditorAssetLibrary.save_asset(cfg["CHAR_MESH"], only_if_is_dirty=True)
                log("mesh PostProcess ABP -> %s (saved)" % gen_cls.get_name())
            except Exception as e:
                # 骨架不兼容等赋值失败: 视为跳过 (舞蹈由 Sequencer 按同名骨直接驱动)
                log("WARN: PostProcess ABP 赋值失败, 跳过挂载 (%s)" % e)
                return True
        else:
            log("mesh PostProcess ABP already set, skip")
    return True


@step("attach ABP_Post")
def _attach_abp_step(cfg, actor):
    return attach_abp(cfg, actor)


def wire_camera(cfg, seq):
    """VMD 相机 LevelSequence 接为子序列, 接管 Camera Cuts"""
    if not cfg.get("CAM_SEQ"):
        log("no camera seq, keep existing camera cuts")
        return True
    cam = unreal.EditorAssetLibrary.load_asset(cfg["CAM_SEQ"])
    if not isinstance(cam, unreal.LevelSequence):
        log("camera asset is %s, not LevelSequence — skip" % cam.get_class().get_name())
        return True
    seq_len = SEQX.get_playback_end(seq)
    tracks = SEQX.find_tracks_by_type(seq, unreal.MovieSceneSubTrack)
    # 幂等保护: 已存在多个子序列段(属性读取失败的旧段叠加)时先清空该轨再重建
    for t in tracks:
        secs = list(TRKX.get_sections(t))
        wired = []
        for s in secs:
            try:
                sub = s.get_editor_property("sub_sequence")
                if sub is not None:
                    wired.append(sub)
            except Exception:
                continue
        if len(secs) > 1 or len(wired) > 1:
            for s in secs:
                try:
                    TRKX.remove_section(t, s)
                except Exception:
                    pass
            log("cleaned %d stale subsequence section(s)" % len(secs))
        elif wired:
            log("camera subsequence already wired, skip")
            return True
    sub_track = tracks[0] if tracks else SEQX.add_track(seq, unreal.MovieSceneSubTrack)
    sec = None
    for attempt in (lambda: TRKX.add_section(sub_track), lambda: sub_track.add_section()):
        try:
            sec = attempt()
            break
        except Exception:
            sec = None
    if not sec:
        log("WARN: 手动把 %s 拖进 Sequencer 子序列轨道即可" % cfg["CAM_SEQ"])
        return True
    from mv_common import set_range
    set_range(sec, 0, seq_len)
    wired = False
    for prop in ("sub_sequence", "SubSequence"):
        try:
            sec.set_editor_property(prop, cam)
            log("camera VMD subsequence wired 0-%d" % seq_len)
            wired = True
            break
        except Exception:
            continue
    # 先接新子序列、成功后才删旧 CameraCut 段; 写失败时抛错让 @step 记失败,
    # 旧切镜原样保留 (不会既没接上又丢了旧切镜)。
    if not wired:
        raise RuntimeError("sub_sequence 属性写入失败: %s (旧 CameraCut 段未删除)" % cfg["CAM_SEQ"])
    for cut_track in SEQX.find_tracks_by_type(seq, unreal.MovieSceneCameraCutTrack):
        removed = 0
        for s in list(TRKX.get_sections(cut_track)):
            try:
                TRKX.remove_section(cut_track, s)
                removed += 1
            except Exception:
                pass
        if removed:
            log("removed %d old equal-split camera cut section(s)" % removed)
    return True


@step("wire camera subsequence")
def _wire_camera_step(cfg, seq):
    return wire_camera(cfg, seq)


def assert_skeleton_match(cfg):
    """动画与模型必须同骨架。挂错骨架时 Sequencer 只会写进 params.animation
    而画面完全不动, 必须在建轨前拦住。"""
    mesh = load_asset_safe(cfg["CHAR_MESH"], "角色网格")
    want = mesh.get_editor_property("skeleton").get_path_name()
    for key in ("DANCE_ANIM", "EXPR_ANIM"):
        path = cfg.get(key)
        if not path:
            continue
        anim = load_asset_safe(path, key)
        got = anim.get_editor_property("skeleton").get_path_name()
        if got != want:
            raise RuntimeError(
                "骨架不匹配: %s 用 %s, 模型用 %s; 请先用 retarget_to_fbx_model.py 重定向"
                % (key, got, want))
        log("[skeleton] %s OK (%s)" % (key, want))
    return True


@step("add music track")
def _music_step(cfg, seq):
    # add_music_track 返回 False = 音频绑定失败; step 装饰器只认异常, 须抛错记失败
    if not add_music_track(cfg, seq):
        raise RuntimeError("add_music_track 绑定音频失败 (成片将无声)")
    return True


@step("bind dance & expression tracks")
def bind_anims(cfg, seq, binding):
    assert_skeleton_match(cfg)
    # 顺序重要: Expression 先建(先求值), Dance 后建(后求值接管身体骨骼)
    clear_anim_tracks(binding)
    if cfg.get("EXPR_ANIM"):
        add_anim_track(cfg, seq, binding, cfg["EXPR_ANIM"], "Expression")
    add_anim_track(cfg, seq, binding, cfg["DANCE_ANIM"], "Dance")
    return True


REQUIRED = ("CHAR_MESH", "DANCE_ANIM")
OPTIONAL = ("ABP_POST", "EXPR_ANIM", "CAM_SEQ", "MUSIC")


def run(cfg):
    """MMD 管线入口。cfg 键见 mv_pipeline.py CONFIG_MMD。
    任一步骤失败即跳过后续且不落盘; finish() 保证报告必写。"""
    from mv_common import set_tag
    set_tag("MVPipe_MMD")
    log("=" * 60)
    log("MV MMD pipeline start: %s" % cfg["MV_NAME"])
    try:
        verify_assets(cfg, REQUIRED, OPTIONAL)
        if steps_failed():
            return finish()
        if not load_level(cfg.get("STAGE_MAP") or scene("stage")):
            raise RuntimeError("load stage failed")
        actor = spawn_character(cfg)
        if cfg.get("ABP_POST"):
            _attach_abp_step(cfg, actor)
            if steps_failed():
                log("关键步骤失败 (attach ABP_Post), 跳过建轨与保存")
                return finish()
        else:
            log("ABP_POST 未配置: 离线重定向链路, Sequencer 动画轨直接驱动")
        seq = ensure_master(cfg) if cfg.get("CREATE_MASTER", True) else load_asset_safe(cfg["MASTER_SEQ"], "主序列")
        if align_length(cfg, seq):
            pass                            # 音乐定长度
        else:
            # 无音乐: 长度对齐舞蹈时长, 避免舞蹈被 min(dur, seq_len) 静默截断
            dance = load_asset_safe(cfg["DANCE_ANIM"], "舞蹈动画")
            frames = int(round(float(dance.get_editor_property("sequence_length")) * cfg["FPS"])) + 1
            SEQX.set_playback_start(seq, 0)
            SEQX.set_playback_end(seq, frames)
            SEQX.set_display_rate(seq, unreal.FrameRate(cfg["FPS"], 1))
            log("no music: sequence length -> %d frames (dance %s)" % (frames, dance.get_name()))
        binding = bind_character(cfg, seq, actor)
        bind_anims(cfg, seq, binding)
        if steps_failed():
            log("动画轨失败, 跳过相机/音乐/保存")
            return finish()
        _wire_camera_step(cfg, seq)
        _music_step(cfg, seq)
        if steps_failed():
            return finish()
        save_all(cfg)
    except Exception as e:
        from mv_common import record_error
        record_error(e)
    return finish()

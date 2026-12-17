# -*- coding: utf-8 -*-
"""MV 管线公共层: 两条管线(MMD / UE原生)共用的工具函数。

模块功能：封装两条 UE 管线共用的资产加载、角色生成、序列建轨、音乐对齐与步骤报告原语。
无头运行统一入口见 mv_pipeline.py (调度器)。
"""

import os
import traceback

import unreal

SEQX = unreal.MovieSceneSequenceExtensions
TRKX = unreal.MovieSceneTrackExtensions

# ---- 报告(模块级, 供导入期装饰器使用; set_tag 切换输出文件名) ----
TAG = "MVPipe"
RESULTS = []
DETAIL = []


def set_tag(tag):
    global TAG
    TAG = tag


def env_check(min_avail_commit_gb=8.0):
    """环境前置检查: 可用提交内存(物理+页面文件)不足时提前退出, 避免硬崩(OOM 崩溃 Python 捕不到)"""
    import ctypes

    class MEMORYSTATUSEX(ctypes.Structure):
        _fields_ = [
            ("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
            ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
        ]

    try:
        st = MEMORYSTATUSEX()
        st.dwLength = ctypes.sizeof(st)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st))
        avail_gb = st.ullAvailPageFile / 1024.0 ** 3
        log("env: avail commit %.1f GB (threshold %.1f GB)" % (avail_gb, min_avail_commit_gb))
        if avail_gb < min_avail_commit_gb:
            log("[err] 可用提交内存不足 %.1fGB (当前 %.1fGB)。" % (min_avail_commit_gb, avail_gb))
            log("[err] 请关闭占内存的程序, 并把页面文件调到 16-24GB 后重试。")
            return False
        return True
    except Exception as e:
        log("[warn] env check failed (%s), continue" % e)
        return True


def steps_failed():
    """任一步骤失败即 True (失败路径应跳过后续步骤且不落盘)"""
    return any(not ok for _, ok, _ in RESULTS)


def record_error(exc):
    """把未捕获异常写进报告并计入失败步骤。

    只追加 DETAIL 会让 finish() 因为 RESULTS 为空而报「DONE (0/0 steps ok)」
    并返回 True，调度层据此 exit 0：一次真实崩溃会被完整伪装成成功。
    """
    DETAIL.append("UNCAUGHT EXCEPTION: %r" % exc)
    DETAIL.append(traceback.format_exc())
    RESULTS.append(("uncaught_exception", False, repr(exc)))


def log(msg):
    DETAIL.append(str(msg))
    print("[%s] %s" % (TAG, msg))


def step(name):
    def deco(fn):
        def wrapped(*a, **kw):
            try:
                r = fn(*a, **kw)
                RESULTS.append((name, True, "OK"))
                return r
            except Exception:
                log("STEP FAILED: %s" % name)
                traceback.print_exc()
                RESULTS.append((name, False, "see log"))
                return None
        return wrapped
    return deco


def finish():
    log("-" * 60)
    for name, ok_, info in RESULTS:
        log("[%s] %s (%s)" % ("OK " if ok_ else "ERR", name, info))
    bad = [n for n, ok_, _ in RESULTS if not ok_]
    n_ok = sum(1 for _, ok_, _ in RESULTS if ok_)
    if not RESULTS:
        # 不能把「合法 0 步骤」判成失败：import_cc5 / import_humgen /
        # _optimize_stage_headless 全程不用 @step，成败由脚本自身 ok_all/SystemExit 定。
        # 但也不冒充 DONE；崩溃时 record_error() 已写进 RESULTS，会走 PARTIAL 分支。
        verdict = "NO_STEPS"
        log("[INFO] 本脚本未登记 @step，成败由脚本自身的 ok_all / SystemExit 判定")
    else:
        verdict = "DONE" if not bad else "PARTIAL: %s" % bad
    log("PIPELINE %s (%d/%d steps ok)" % (verdict, n_ok, len(RESULTS)))
    try:
        # 统一落到 Saved/MV/Log/<YYYYMMDD>/, 不再散在 Saved/
        from ue.log import write_report
        out = write_report("%s_result.txt" % TAG, "\n".join(DETAIL))
        log("report -> %s" % out)
        # 统一报告契约：envelope JSON 与旧 .txt 并存（指纹 / epoch /
        # run_complete / verdict），供 ue.preflight 等验收层消费。
        from ue import report as mv_report
        mv_report.write_report(
            os.path.splitext(out)[0] + ".json",
            {"steps": [{"name": n, "ok": ok_, "info": info}
                       for n, ok_, info in RESULTS],
             "failed": bad},
            generator=TAG,
            verdict=(mv_report.VERDICT_FAIL if bad
                     else mv_report.VERDICT_PASS),
            counts={"PASS": n_ok, "FAIL": len(bad)},
            run_complete=not bad,
            sources=[])
        log("envelope -> %s" % (out[:-4] + ".json"))
    except Exception as e:
        log("[warn] 报告落盘失败: %s" % e)
    log("=" * 60)
    return not bad


def set_range(sec, start, end):
    try:
        unreal.MovieSceneSectionExtensions.set_range(sec, int(start), int(end))
        return True
    except Exception:
        try:
            sec.set_start_frame(int(start))
            sec.set_end_frame(int(end))
            return True
        except Exception:
            return False


def load_level(path):
    sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    try:
        return sub.load_level(path)
    except Exception:
        return unreal.EditorLevelLibrary.load_level(path)


def get_world():
    return unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()


def save_level():
    sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    try:
        return sub.save_current_level()
    except Exception:
        return unreal.EditorLevelLibrary.save_current_level()


def load_asset_safe(path, label):
    a = unreal.load_asset(path) if path else None
    if a is None:
        raise RuntimeError("cannot load %s: %s" % (label, path))
    return a


def _asset_missing(p):
    """校验单个资产路径(或路径列表); 返回缺失列表"""
    if p is None:
        return []
    if isinstance(p, (list, tuple)):
        out = []
        for x in p:
            out.extend(_asset_missing(x))
        return out
    if isinstance(p, str) and p and not unreal.EditorAssetLibrary.does_asset_exist(p):
        return [p]
    return []


def verify_assets(cfg, required, optional):
    missing = []
    for key in required:
        for m in _asset_missing(cfg.get(key)):
            missing.append("%s=%s" % (key, m))
    if missing:
        raise RuntimeError("missing assets: %s" % "; ".join(missing))
    for key in optional:
        miss = _asset_missing(cfg.get(key))
        if miss:
            log("WARN: optional %s 不存在(%s), 跳过" % (key, ",".join(miss)))
            cfg[key] = None
    log("all required assets present")


def find_actor(cfg, label_key="ACTOR_LABEL"):
    world = get_world()
    for a in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.Actor):
        if a.get_actor_label() == cfg[label_key]:
            return a
    return None


def spawn_character(cfg, label_key="ACTOR_LABEL"):
    actor = find_actor(cfg, label_key)
    if actor:
        log("character exists, reuse: %s" % actor.get_actor_label())
        return actor
    mesh = load_asset_safe(cfg["CHAR_MESH"], "角色网格")
    loc = unreal.Vector(*cfg["SPAWN_LOC"])
    # UE Python 位置参数顺序是 (roll, pitch, yaw)，SPAWN_YAW 必须落到 yaw
    rot = unreal.Rotator(roll=0.0, pitch=0.0,
                         yaw=float(cfg.get("SPAWN_YAW", 0.0)))
    actor = unreal.EditorLevelLibrary.spawn_actor_from_class(unreal.SkeletalMeshActor, loc, rot)
    if not actor:
        raise RuntimeError("spawn SkeletalMeshActor failed")
    comp = actor.get_editor_property("skeletal_mesh_component")
    mesh_ok = False
    for prop in ("skeletal_mesh_asset", "skeletal_mesh"):
        try:
            comp.set_editor_property(prop, mesh)
            if comp.get_editor_property(prop) is not None:
                mesh_ok = True
                break
        except Exception:
            continue
    if not mesh_ok:
        unreal.EditorLevelLibrary.destroy_actor(actor)
        raise RuntimeError("mesh attach failed, spawned default pawn destroyed")
    actor.set_actor_label(cfg[label_key])
    log("spawned %s" % cfg[label_key])
    return actor


def ensure_master(cfg):
    """主序列不存在则按 cfg["MASTER_SEQ"] 创建 (/Game/MV/Sequences/<MV名>/MV_Master_<模型>)。"""
    if unreal.EditorAssetLibrary.does_asset_exist(cfg["MASTER_SEQ"]):
        seq = unreal.EditorAssetLibrary.load_asset(cfg["MASTER_SEQ"])
        log("reuse master sequence")
    else:
        d = cfg["MASTER_SEQ"].rsplit("/", 1)[0]
        name = cfg["MASTER_SEQ"].rsplit("/", 1)[-1]
        unreal.EditorAssetLibrary.make_directory(d)
        seq = unreal.AssetToolsHelpers.get_asset_tools().create_asset(
            name, d, unreal.LevelSequence, unreal.LevelSequenceFactoryNew())
        log("created master sequence")
    if not seq:
        raise RuntimeError("master sequence unavailable")
    SEQX.set_display_rate(seq, unreal.FrameRate(cfg["FPS"], 1))
    return seq


def bind_character(cfg, seq, actor, label_key="ACTOR_LABEL"):
    name = cfg[label_key]
    for b in SEQX.get_bindings(seq):
        if b.get_name() == name:
            log("binding ready: %s" % name)
            return b
    from ue.spawnable import add_actor_binding
    return add_actor_binding(seq, actor, name)


def clear_anim_tracks(binding):
    for t in list(binding.get_tracks()):
        if isinstance(t, unreal.MovieSceneSkeletalAnimationTrack):
            binding.remove_track(t)


def add_anim_track(cfg, seq, binding, anim_path, track_name):
    anim = load_asset_safe(anim_path, "动画")
    seq_len = SEQX.get_playback_end(seq)
    track = binding.add_track(unreal.MovieSceneSkeletalAnimationTrack)
    try:
        TRKX.set_display_name(track, track_name)
    except Exception:
        pass
    sec = None
    for attempt in (lambda: TRKX.add_section(track), lambda: track.add_section()):
        try:
            sec = attempt()
            break
        except Exception:
            sec = None
    dur = int(round(float(anim.get_editor_property("sequence_length")) * cfg["FPS"]))
    set_range(sec, 0, min(dur, seq_len))
    ok = False
    try:
        params = sec.get_editor_property("params")
        params.set_editor_property("animation", anim)
        sec.set_editor_property("params", params)
        chk = sec.get_editor_property("params").get_editor_property("animation")
        ok = chk is not None and chk.get_path_name() == anim.get_path_name()
    except Exception as e:
        log("params err: %s" % e)
    log("track '%s': %s frames 0-%d attached=%s" % (track_name, anim.get_name(), min(dur, seq_len), ok))
    if not ok:
        raise RuntimeError("attach anim failed: %s" % track_name)


def align_length(cfg, seq):
    if not cfg.get("MUSIC"):
        log("no music, skip length align")
        return False
    snd = load_asset_safe(cfg["MUSIC"], "音乐")
    dur = float(snd.get_editor_property("duration"))
    frames = int(round(dur * cfg["FPS"]))
    old = SEQX.get_playback_end(seq)
    SEQX.set_playback_start(seq, 0)
    SEQX.set_playback_end(seq, frames)
    SEQX.set_display_rate(seq, unreal.FrameRate(cfg["FPS"], 1))
    log("sequence length %d -> %d frames (music %.1fs @%dfps)" % (old, frames, dur, cfg["FPS"]))
    return True


def add_music_track(cfg, seq):
    if not cfg.get("MUSIC"):
        log("no music, skip audio track")
        return True
    snd = load_asset_safe(cfg["MUSIC"], "音乐")
    if not isinstance(snd, unreal.SoundWave):
        log("music is %s, not SoundWave — skip" % snd.get_class().get_name())
        return True
    for t in SEQX.find_tracks_by_type(seq, unreal.MovieSceneAudioTrack):
        for s in list(TRKX.get_sections(t)):
            try:
                if s.get_editor_property("sound") == snd:
                    log("audio track already wired, skip")
                    return True
            except Exception:
                pass
    track = SEQX.add_track(seq, unreal.MovieSceneAudioTrack)
    sec = track.add_section()
    total = SEQX.get_playback_end(seq)
    set_range(sec, 0, total)
    try:
        sec.set_editor_property("sound", snd)
        log("audio track 0-%d -> %s" % (total, snd.get_name()))
    except Exception as e:
        log("ERR: 音频 section 绑定失败 (%r), 手动把 %s 拖到音频轨" % (e, cfg["MUSIC"]))
        return False
    return True


def save_all(cfg):
    """仅在无失败步骤时调用 (失败路径落盘会留半成品)"""
    unreal.EditorAssetLibrary.save_asset(cfg["MASTER_SEQ"], only_if_is_dirty=False)
    save_level()
    unreal.EditorLoadingAndSavingUtils.save_dirty_packages(True, True)
    log("saved all")
    return True


# ============ 相机/绑定公共函数 (setup_mv_project / sections_fill 共用) ============

def find_or_spawn_camera(name, loc=(0.0, 0.0, 200.0)):
    """舞台找 MV_Cam_* 相机, 没有则补建 CineCameraActor (幂等)。"""
    world = get_world()
    for a in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.Actor):
        if a.get_actor_label() == name:
            return a
    actor = unreal.EditorLevelLibrary.spawn_actor_from_class(
        unreal.CineCameraActor, unreal.Vector(*loc), unreal.Rotator())
    actor.set_actor_label(name)
    log("camera spawned: %s (舞台无预设, 朝向需编辑器内调整)" % name)
    return actor


def possess_binding(seq, actor, name):
    """Possessable 绑定 (幂等: 同名复用); 与 bind_character 的区别是允许任意 actor/名字。"""
    for b in SEQX.get_bindings(seq):
        if b.get_name() == name:
            return b
    b = SEQX.add_possessable(seq, actor)
    try:
        b.set_name(name)
    except Exception:
        pass
    if b is None:
        raise RuntimeError("cannot possess %s" % name)
    return b


def add_camera_cut_section(seq, cam_binding, f0, f1, clear=True):
    """CameraCutTrack 幂等重建: clear=True 清旧段 -> 新段 set_range -> 绑相机 binding id。

    多机位一次建多段时首段 clear=True、后续 clear=False。
    """
    tracks = SEQX.find_tracks_by_type(seq, unreal.MovieSceneCameraCutTrack)
    track = tracks[0] if tracks else SEQX.add_track(seq, unreal.MovieSceneCameraCutTrack)
    if clear:
        for s in list(TRKX.get_sections(track)):
            try:
                TRKX.remove_section(track, s)
            except Exception:
                pass
    sec = None
    for attempt in (lambda: TRKX.add_section(track), lambda: track.add_section()):
        try:
            sec = attempt()
            break
        except Exception:
            sec = None
    set_range(sec, f0, f1)
    bid = None
    try:
        bid = SEQX.get_binding_id(seq, cam_binding)
    except Exception:
        pass
    if bid is None:
        raise RuntimeError("cannot get binding id for %s" % cam_binding.get_name())
    try:
        sec.set_editor_property("camera_binding_id", bid)
    except Exception as e:
        raise RuntimeError("camera cut bind failed: %s" % e)
    got = sec.get_camera_binding_id() if hasattr(sec, "get_camera_binding_id") else None
    # UE 结构体 == 比较不可靠, 无异常 + get 回读非空即视为成功
    log("camera cut %d-%d -> %s (readback=%s)" % (
        f0, f1, cam_binding.get_name(), got is not None))
    return sec

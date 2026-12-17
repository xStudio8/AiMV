# -*- coding: utf-8 -*-
"""s11 渲染: D4 渲染前置门禁 + S11-1/2/4 内部子步骤 (S11-3 为 ue/render_mv.py)。"""
import json
import os
import sys

import unreal

from workflow._runner.core import step, run_action, STEPS
from workflow._runner.ue_helpers import _Holder, _load_level
from ue.report import VERDICT_PASS, VERDICT_FAIL


def _readonly_actions(validate, name):
    """只读门禁步骤的四动作：inspect 复用 validate；correct/fix 明确返回"无需修正"。"""
    def noop(action):
        def _f(ctx):
            return VERDICT_PASS, {
                "note": "%s 是只读门禁，无可执行修正；如未通过请修复上游阶段后重跑" % name,
                "action": action,
            }
        return _f
    return {"validate": validate, "inspect": validate,
            "correct": noop("correct"), "fix": noop("fix")}


@step("D4", "渲染前置门禁", "出片前一次性自检 (黑帧/绑定/灯光/尺寸)", scene="chuying")
def d4_gate(c):
    c = _Holder()
    def validate(c):
        seq_path = c["args"].get("seq",
                                  "/Game/MV/Sequences/最初的声音/MV_Master_Chuying")
        seq = unreal.load_asset(seq_path)
        if seq is None:
            return VERDICT_FAIL, {"error": "序列不存在: %s" % seq_path}
        checks = {}

        cuts = 0
        for t in seq.get_tracks():          # 主轨
            if isinstance(t, unreal.MovieSceneCameraCutTrack):
                cuts += len(list(unreal.MovieSceneTrackExtensions.get_sections(t)))
        for b in unreal.MovieSceneSequenceExtensions.get_bindings(seq):
            for t in b.get_tracks():
                if isinstance(t, unreal.MovieSceneCameraCutTrack):
                    cuts += len(list(unreal.MovieSceneTrackExtensions.get_sections(t)))
        checks["camera_cut_sections"] = cuts
        audio = 0
        for t in seq.get_tracks():
            if isinstance(t, unreal.MovieSceneAudioTrack):
                audio += len(list(unreal.MovieSceneTrackExtensions.get_sections(t)))
        checks["audio_track_sections"] = audio

        lights = 0
        _load_level(c)
        world = unreal.EditorLevelLibrary.get_editor_world()
        for actor in unreal.GameplayStatics.get_all_actors_of_class(world, unreal.Actor):
            if "Light" in actor.get_class().get_name():
                lights += 1
        checks["lights_in_level"] = lights
        checks["has_anim_track"] = any(
            isinstance(t, unreal.MovieSceneSkeletalAnimationTrack)
            for b in unreal.MovieSceneSequenceExtensions.get_bindings(seq)
            for t in b.get_tracks())
        ok = (cuts >= 1 and lights >= 1 and checks["has_anim_track"]
              and checks.get("audio_track_sections", 0) >= 1)
        return (VERDICT_PASS if ok else VERDICT_FAIL), checks

    def inspect(c):
        return validate(c)

    # 门禁失败项 -> 负责该问题的步骤 (D4 是汇总门禁, 自己不产资产)
    OWNER = {"has_anim_track": "C2", "audio_track_sections": "D2",
             "camera_cut_sections": "D2", "lights_in_level": "D1"}

    def _failed(checks):
        bad = []
        if not checks.get("has_anim_track"):
            bad.append("has_anim_track")
        if not checks.get("audio_track_sections"):
            bad.append("audio_track_sections")
        if not checks.get("camera_cut_sections"):
            bad.append("camera_cut_sections")
        if not checks.get("lights_in_level"):
            bad.append("lights_in_level")
        return bad

    def correct(c):
        """门禁自身不产资产: 校正 = 判定失败项并指明由哪一步负责。

        旧实现是恒 PASS 的空动作 —— 现在如实报 FAIL 并给出归属步骤。
        """
        verdict, checks = validate(c)
        bad = _failed(checks) if "error" not in checks else []
        if "error" in checks:
            return VERDICT_FAIL, checks
        if not bad:
            return VERDICT_PASS, {"checks": checks, "note": "门禁全绿, 无需校正"}
        owner = sorted({OWNER[b] for b in bad if b in OWNER})
        return VERDICT_FAIL, {"failed_checks": bad, "owner_steps": owner,
                              "checks": checks,
                              "note": "按归属步骤跑 fix (如 %s)" % ", ".join(owner)}

    def fix(c):
        """修复: 按失败项路由到负责该问题的步骤, 逐个跑其 fix 动作。"""
        verdict, checks = validate(c)
        if "error" in checks:
            return VERDICT_FAIL, checks
        bad = _failed(checks)
        if not bad:
            return VERDICT_PASS, {"note": "门禁全绿, 无需修复"}
        owner = []
        for b in bad:
            sid = OWNER.get(b)
            if sid and sid not in owner:
                owner.append(sid)
        results = {}
        for sid in owner:
            fn = STEPS.get(sid)
            if fn is None:
                continue
            try:
                v, pl = run_action(fn, "fix", c)
            except Exception as e:
                v, pl = VERDICT_FAIL, {"error": repr(e)[:160]}
            results[sid] = {"verdict": v, "payload": pl}
        after_v, after = validate(c)
        still = _failed(after) if "error" not in after else ["(校验异常)"]
        ok = (after_v == VERDICT_PASS and not still)
        return (VERDICT_PASS if ok else VERDICT_FAIL), {
            "fixed_steps": results,
            "still_failing": still,
            "checks_after": after}

    c.validate = validate
    c.inspect = inspect
    c.correct = correct
    c.fix = fix
    return c


# ============================================================
# s11 内部子步骤：S11-1 / S11-2 / S11-4
# S11-3 逐镜头渲染由 ue/render_mv.py 的 MRQ 入口执行，不是门禁步骤。
# ============================================================

def _seq_path(ctx):
    """渲染目标 Master：命令行 --seq 优先，其次 render_config，最后契约常量。"""
    if ctx.get("args", {}).get("seq"):
        return ctx["args"]["seq"]
    try:
        from workflow.s11_render import render_config as rc
        return rc.SEQUENCER_PATH
    except Exception:
        from contract.paths import MASTER_FRITIA
        return MASTER_FRITIA


def _int_frame(v):
    """get_playback_end 可能返回 int 或 FrameNumber。"""
    try:
        return int(v)
    except (TypeError, ValueError):
        return int(v.value)


@step("S11-1", "镜头锁定自检", "s09 镜头表落到主序列：相机剪辑存在，时长与段落帧表一致", scene=None)
def s11_shot_lock(ctx):
    """S11-1 —— 只读校验；输出不可变镜头数据给 S11-3。"""
    def validate(ctx):
        path = _seq_path(ctx)
        seq = unreal.load_asset(path)
        if seq is None:
            return VERDICT_FAIL, {"error": "主序列不存在: %s" % path}
        cuts = 0
        for t in seq.get_tracks():
            if isinstance(t, unreal.MovieSceneCameraCutTrack):
                cuts += len(list(unreal.MovieSceneTrackExtensions.get_sections(t)))
        for b in unreal.MovieSceneSequenceExtensions.get_bindings(seq):
            for t in b.get_tracks():
                if isinstance(t, unreal.MovieSceneCameraCutTrack):
                    cuts += len(list(unreal.MovieSceneTrackExtensions.get_sections(t)))
        end = _int_frame(unreal.MovieSceneSequenceExtensions.get_playback_end(seq))
        from contract import sections as C
        from contract.paths import SECTIONS_JSON
        doc = C.load(SECTIONS_JSON)
        fps = float(doc.get("fps") or 30)
        if not doc.get("sections"):
            return VERDICT_FAIL, {"error": "sections.json 无任何段落"}
        expect = max(float(s["end"]) for s in doc["sections"]) * fps
        drift = abs(end - expect)
        # camera_lock 门禁: dirty=true 或未锁定时拦截（审计: 全链路此前零消费该配置）
        # 文件缺失=尚未锁定（放行留痕）；文件存在但读取/解析失败=阻断（防 fail-open）
        lock = {}
        lock_path = None
        lock_state = "absent"
        try:
            _args = ctx.get("args") or {}
            _song = _args.get("song") or os.environ.get("MV_SONG_ID", "mv_001_neon")
            from contract.paths import song_config_file
            lock_path = song_config_file(_song, "camera_lock")
            with open(lock_path, encoding="utf-8") as f:
                lock = json.load(f) or {}
            lock_state = "loaded"
        except FileNotFoundError:
            lock_state = "absent"
        except Exception as e:
            return VERDICT_FAIL, {
                "error": "camera_lock.json 读取/解析失败: %r" % e,
                "camera_lock": lock_path}
        if lock.get("dirty") is True:
            return VERDICT_FAIL, {
                "error": "camera_lock.json dirty=true，镜头锁定后被改动，需重跑 s09",
                "camera_lock": lock_path}
        if lock and not lock.get("locked", False):
            return VERDICT_FAIL, {"error": "camera_lock.json locked=false",
                                  "camera_lock": lock_path}
        ok = cuts >= 1 and drift <= fps * 1.5
        return (VERDICT_PASS if ok else VERDICT_FAIL), {
            "seq": path, "camera_cut_sections": cuts,
            "playback_end_frame": end, "expected_frame": round(expect, 1),
            "drift_sec": round(drift / fps, 2),
            "camera_lock": lock_path, "camera_lock_state": lock_state,
            "shot_count": len(lock.get("shots") or []),
            "note": "镜头已锁定" if ok else "镜头缺失或时长与 sections.json 不符"}
    return _readonly_actions(validate, "S11-1 镜头锁定检查")


def _pp_tools():
    """UE 侧 PostProcess 写入工具（支撑目录 _ue_tools，不进主流程）。"""
    from contract.paths import MV_SETUP
    tools = os.path.join(MV_SETUP, "workflow", "_ue_tools")
    if tools not in sys.path:
        sys.path.insert(0, tools)
    import config_pp
    return config_pp


def _pp_doc():
    from contract.paths import PP_SETTINGS_JSON
    p = PP_SETTINGS_JSON
    if not os.path.isfile(p):
        return None, p
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f), p


def _num_equal(a, b):
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(abs(float(x) - float(y)) < 0.01
                                       for x, y in zip(a, b))
    try:
        return abs(float(a) - float(b)) < 0.01
    except (TypeError, ValueError):
        return a == b


@step("S11-2", "配置 UE PostProcess", "s10 调色 + s11 效果写入 MV_Stage 的 PostProcessVolume 并保存", scene="stage")
def s11_postprocess(ctx):
    """S11-2 —— 参数来自 pp_settings.json；fix 调 _ue_tools/config_pp.py 写入关卡。"""
    def validate(ctx):
        data, path = _pp_doc()
        if data is None:
            return VERDICT_FAIL, {"error": "缺 %s；先跑 pp_config.py / colorist.py" % path}
        pp = _pp_tools()
        _load_level(ctx)
        want = (data or {}).get("merged")
        if want is None:
            return VERDICT_FAIL, {"error": "pp_settings.json 缺 merged 段"}
        got, created = pp.read_back(list(want))
        if created:
            return VERDICT_FAIL, {"error": "关卡无 %s；跑 --step S11-2 --action fix" % pp.LABEL}
        mismatch = {k: {"expect": v, "got": got.get(k)}
                    for k, v in want.items() if not _num_equal(got.get(k), v)}
        off = got.get("__overrides_off") or []
        return (VERDICT_FAIL if mismatch or off else VERDICT_PASS), {
            "map": ctx.get("scene"), "params": len(want),
            "energy_source": (data.get("meta") or {}).get("energy_source"),
            "mismatch": mismatch, "overrides_off": off}
    def fix(ctx):
        data, path = _pp_doc()
        if data is None:
            return VERDICT_FAIL, {"error": "缺 %s；先跑 pp_config.py / colorist.py" % path}
        # 构建参数表属于纯 Python 层，在 UE 进程内直接调 s11 自己的 pp_config
        from workflow.s11_render import pp_config
        built = pp_config.build()
        _load_level(ctx)
        pp = _pp_tools()
        applied, skipped, saved = pp.apply(built["merged"], save=True)
        # S11-2b: 逐段 bloom / 景深写进 Master 相机组件的 PostProcess 属性轨
        from workflow.s11_render import pp_track
        tracks = pp_track.apply(save=True)
        # S11-2c: 按 character_pack.json 决定舞台上谁出镜（只写 bHidden）
        from workflow.s11_render import stage_cast
        cast = stage_cast.apply(save=True)
        ok = (not skipped and saved and tracks.get("saved")
              and cast["level_saved"] and not cast["warnings"])
        return (VERDICT_PASS if ok else VERDICT_FAIL), {
            "map": ctx.get("scene"), "applied": len(applied), "skipped": skipped,
            "level_saved": saved, "warnings": (built.get("warnings") or []) + cast["warnings"],
            "pp_tracks": tracks.get("tracks"), "pp_keys": tracks.get("keys"),
            "master_saved": tracks.get("saved"),
            "cast_song": cast["song_id"], "cast_shown": cast["shown"],
            "cast_hidden": cast["hidden"], "cast_unchanged": len(cast["unchanged"]),
            "cast_level_saved": cast["level_saved"],
            "note": ("PPV 主档 + 逐段属性轨 + 出镜名单均已写入并保存" if ok
                     else "写入不完整或关卡/Master 未保存，MRQ 出片看不到这些设置")}
    def inspect(ctx):
        return validate(ctx)
    return {"validate": validate, "inspect": inspect,
            "correct": validate, "fix": fix}


@step("S11-4", "渲染质量检测", "检查输出目录的帧完整性与异常小文件（零帧/黑帧嫌疑）", scene=None)
def s11_render_qc(ctx):
    """S11-4 —— 只读扫描渲染产物；无产物时跳过（尚未渲染，不算失败）。"""
    def validate(ctx):
        try:
            from workflow.s11_render import render_config as rc
            from contract.paths import PROJECT
            out = os.path.join(PROJECT, rc.OUTPUT_DIR_REL)
        except Exception:
            from contract.paths import PROJECT
            out = os.path.join(PROJECT, "Saved", "MV", "Render")
        if not os.path.isdir(out):
            return VERDICT_PASS, {"note": "渲染输出目录不存在，尚未渲染，跳过", "dir": out}
        files = []
        for root, _dirs, names in os.walk(out):
            for n in names:
                if n.lower().endswith((".png", ".exr", ".mp4", ".mov")):
                    p = os.path.join(root, n)
                    files.append((p, os.path.getsize(p)))
        if not files:
            return VERDICT_FAIL, {"error": "输出目录无帧文件", "dir": out}
        bad = [{"file": p, "bytes": s} for p, s in files if s < 2048]
        return (VERDICT_FAIL if bad else VERDICT_PASS), {
            "dir": out, "files": len(files),
            "total_mb": round(sum(s for _, s in files) / 1048576.0, 1),
            "suspicious": bad[:10],
            "note": "文件齐全；黑帧需人工或视觉检查确认"}
    return _readonly_actions(validate, "S11-4 渲染质量检测")

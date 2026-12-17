# -*- coding: utf-8 -*-
"""批量生成「基于 UDE / Manny 的完整音乐 MV」编排器（严格版）。

硬性顺序（两阶段，全程只读体检优先，结论一律现场重算）：
  1. 对 batch_mv.json 的每首候选做 UE 运行时只读体检（19 项固定必检项）；
     每项由 ude_batch_contract.audit_checks_template() 的全 FAIL 起步，
     逐项覆盖为 PASS / FAIL，绝不以 INFO / WARN 冒充放行。
  2. 落 ContentAudit_result.{txt,json} envelope（flat "<song>::<key>" checks
     + 逐首 facts / notes / eligible），随后立刻用 mv_report.verify_report
     带外复核；复核不通过即把 audit_report_verified 记为 FAIL。
  3. 只对 CONTRACT.eligible_of(checks) 为真的歌生成；复用 build_manny_mv.py
     的同一套流程（通过 importlib 载入，保留其 __main__ 保护）。
  4. 逐首复核单曲报告 + 磁盘真值（disk_truth），落
     UDE_BatchMV_result.{txt,json} envelope。
  5. PASS 时再调 CONTRACT.verify_bundle 做整包自验，problems 非空即降级 FAIL。

契约单一事实源：ude_batch_contract.py（纯 stdlib，禁止修改）。
不编造资源：缺段落表的歌在配置里显式列 excluded，不静默跳过也不假造段落。
运行：Scripts/MV/pipelines/ude/run_batch_mv.ps1（需先关闭 GUI 编辑器）。
"""

import importlib.util
import json
import os
import sys
import time
import uuid

import unreal

# ---- 契约层：唯一允许的路径/配置派生来源（禁止在别处拼字符串模板） ----
HERE = os.path.dirname(os.path.abspath(__file__))
MV_SETUP = os.path.dirname(os.path.dirname(HERE))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
if MV_SETUP not in sys.path:
    sys.path.insert(0, MV_SETUP)

import ude_batch_contract as CONTRACT
import mv_common
import mv_log
import mv_report
import mv_sections

EAL = unreal.EditorAssetLibrary
TAG = "UDE_BatchMV"

BATCH_FILE = os.path.abspath(
    os.environ.get("UDE_MV_BATCH") or os.path.join(HERE, "batch_mv.json"))
with open(BATCH_FILE, "r", encoding="utf-8") as _f:
    BATCH = json.load(_f)

BASE_CFG_FILE = os.path.abspath(
    os.path.join(HERE, str(BATCH.get("base_config", "manny_mv.json"))))

# 载入单曲生成器：保留 __main__ 保护，不让它自动跑 main()
_spec = importlib.util.spec_from_file_location(
    "ude_single_mv", os.path.join(HERE, "build_manny_mv.py"))
SINGLE = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(SINGLE)


def log(msg):
    print("[%s] %s" % (TAG, msg))


def _load_json(path):
    """读 JSON；任何异常都返回 None，不向外抛。"""
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def _existing_abs(paths):
    """只登记真实存在、绝对路径、去重后的来源文件。"""
    out = []
    for p in paths:
        if not p:
            continue
        ap = os.path.abspath(str(p))
        if os.path.isfile(ap) and ap not in out:
            out.append(ap)
    return out


def _reset_single_state(cfg, tag):
    """每首前 / 后复位共享可变状态，杜绝跨歌污染。

    base = dict(SINGLE.CONFIG) 只在 main() 循环外取一次；这里只做
    「清 RESULTS/DETAIL + 绑定本首 cfg/tag + 清 LAST_REPORT」。
    """
    mv_common.RESULTS[:] = []
    mv_common.DETAIL[:] = []
    SINGLE.CONFIG = dict(cfg)
    SINGLE.CFG_FILE = BATCH_FILE
    SINGLE.TAG_NAME = tag or "UDE_MannyMV"
    SINGLE.LAST_REPORT = None


def audit_song(entry, base, audit_cfg, default_bpm):
    """UE 运行时只读体检。返回 (checks, facts, notes)。

    checks 由 CONTRACT.audit_checks_template() 起步（19 项全 FAIL），逐项覆盖为
    PASS / FAIL；任何异常只落 notes 并把相关检查保持/置为 FAIL，绝不向外抛出，
    保证「段落表异常不会整批崩溃」。绝不修改任何资产。
    """
    checks = CONTRACT.audit_checks_template()
    facts = {}
    notes = {}

    song = entry["song"]
    p = CONTRACT.derive_paths(song)
    cfg = CONTRACT.derive_config(base, entry, default_bpm)
    sec_rel = cfg["SECTIONS_JSON"]
    sec_abs = CONTRACT.sections_abs_path(sec_rel)

    facts["song"] = song
    facts["music_path"] = cfg["MUSIC"]
    facts["sections_file"] = sec_abs
    facts["sections_rel"] = sec_rel
    facts["master_seq"] = cfg["MASTER_SEQ"]
    facts["data_dir"] = cfg["DATA_DIR"]
    facts["cfg_bpm"] = int(cfg["BPM"])
    facts["cfg_fps"] = int(cfg["FPS"])

    # -- 1/2/3. music_exists / music_soundwave / music_duration ---------------
    dur = None
    try:
        music_exists = bool(EAL.does_asset_exist(cfg["MUSIC"]))
    except Exception as exc:
        music_exists = False
        notes["music_exists_error"] = repr(exc)
    checks["music_exists"] = "PASS" if music_exists else "FAIL"

    snd = None
    if music_exists:
        try:
            snd = unreal.load_asset(cfg["MUSIC"])
            facts["music_class"] = type(snd).__name__ if snd else "None"
            checks["music_soundwave"] = (
                "PASS" if isinstance(snd, unreal.SoundWave) else "FAIL")
        except Exception as exc:
            notes["music_soundwave_error"] = repr(exc)
            checks["music_soundwave"] = "FAIL"
        try:
            dur = float(snd.get_editor_property("duration")) if snd else None
            facts["duration"] = round(dur, 3) if dur is not None else None
            checks["music_duration"] = (
                "PASS" if (dur is not None and dur > 0) else "FAIL")
        except Exception as exc:
            dur = None
            notes["music_duration_error"] = repr(exc)
            checks["music_duration"] = "FAIL"
    else:
        checks["music_soundwave"] = "FAIL"
        checks["music_duration"] = "FAIL"

    # -- 5/6/7. sections_file / sections_valid / sections_loadable -------------
    sec_exists = bool(sec_abs and os.path.isfile(sec_abs))
    checks["sections_file"] = "PASS" if sec_exists else "FAIL"

    d = None
    frames = None
    errs = None
    if sec_exists:
        try:
            _d = mv_sections.load(sec_abs)
            _errs = mv_sections.validate(_d)
            _frames = mv_sections.to_frames(_d)
        except (mv_sections.SectionsError, KeyError, TypeError,
                ValueError, OSError, Exception) as exc:
            notes["sections_exception"] = repr(exc)
            checks["sections_valid"] = "FAIL"
            checks["sections_loadable"] = "FAIL"
        else:
            d, errs, frames = _d, _errs, _frames
            checks["sections_loadable"] = "PASS"
            facts["sections_errors"] = list(errs)
            checks["sections_valid"] = "PASS" if not errs else "FAIL"
            facts["sections_count"] = len(d.get("sections") or [])
    # sec_exists == False 时三项保持模板的全 FAIL

    # -- 段落表相关检查（只在 d/frames 可用时才有机会 PASS） ------------------
    fps_sec = None
    last_frame = None
    if d is not None and frames is not None:
        try:
            fps_sec = int(d["fps"])
        except (KeyError, TypeError, ValueError) as exc:
            notes["fps_error"] = repr(exc)
        last_frame = max((en for _sid, _st, en in frames), default=0)
        facts["sections_fps"] = fps_sec
        facts["sections_end_frame"] = last_frame

        # 4. duration_match（dur=None 必须显式写 FAIL，不能漏写）
        if dur is None or fps_sec is None:
            checks["duration_match"] = "FAIL"
            notes["duration_match_reason"] = (
                "音乐时长或段落 fps 不可得，无法比对（按 FAIL 处理）")
        else:
            audio_frames = int(round(dur * fps_sec))
            drift = abs(audio_frames - last_frame)
            facts["audio_frames"] = audio_frames
            facts["duration_drift_frames"] = drift
            checks["duration_match"] = (
                "PASS" if drift <= int(audit_cfg["max_duration_drift_frames"])
                else "FAIL")

        # 8. camera_names（cam=None 按生成端回退规则视为 MV_Cam_Wide）
        known = set(audit_cfg["known_cameras"])
        cams = []
        for s in (d.get("sections") or []):
            cam = s.get("cam")
            cams.append(cam if cam is not None else "MV_Cam_Wide")
        unknown = sorted({str(c) for c in cams if c not in known})
        facts["unknown_cameras"] = unknown
        facts["cameras_used"] = sorted({str(c) for c in cams})
        checks["camera_names"] = "PASS" if not unknown else "FAIL"

        # 9. song_audio_identity
        d_song = d.get("song")
        d_audio = d.get("audio")
        facts["sections_song"] = d_song
        facts["sections_audio"] = d_audio
        ok_identity = (d_song == entry["song"] and
                       isinstance(d_audio, str) and bool(d_audio.strip()))
        checks["song_audio_identity"] = "PASS" if ok_identity else "FAIL"

        # 10. bpm_consistent（占位 BPM 场景逐首写 notes）
        entry_bpm = entry.get("bpm")
        sec_bpm = d.get("bpm")
        declared = entry_bpm if entry_bpm is not None else sec_bpm
        cfg_bpm = int(cfg["BPM"])
        placeholder = False
        if declared is None:
            placeholder = (cfg_bpm == int(default_bpm))
            checks["bpm_consistent"] = "PASS" if placeholder else "FAIL"
        else:
            try:
                checks["bpm_consistent"] = (
                    "PASS" if int(declared) == cfg_bpm else "FAIL")
            except (TypeError, ValueError):
                checks["bpm_consistent"] = "FAIL"
        facts["bpm"] = cfg_bpm
        facts["bpm_declared"] = declared
        facts["bpm_placeholder"] = bool(placeholder)
        facts["bpm_source"] = ("entry" if entry_bpm is not None else
                               "sections" if sec_bpm is not None else
                               "default_placeholder")
        if placeholder:
            notes["bpm_placeholder_documented"] = True
            notes["bpm_placeholder_note"] = (
                "段落表与 entry 均未提供 bpm，cfg 采用 default_bpm=%s，"
                "属结构占位而非音乐分析结果" % default_bpm)

        # 11. fps_consistent
        checks["fps_consistent"] = (
            "PASS" if (fps_sec is not None and fps_sec == int(cfg["FPS"]))
            else "FAIL")
    else:
        checks["duration_match"] = "FAIL"
        notes["duration_match_reason"] = "段落表不可读，无法给出段落末帧"
    facts.setdefault("bpm_placeholder", False)
    facts.setdefault("bpm_source", "unknown")
    facts.setdefault("bpm", int(cfg["BPM"]))

    # 12. paths_match（facts 与实际 cfg + 唯一派生路径逐项绑定）
    cfg_sections_dir = "/Game/MV/Sequences/%s/Sections" % cfg.get("MV_NAME")
    pairs = (
        ("MV_NAME", cfg.get("MV_NAME"), p["MV_NAME"]),
        ("MASTER_SEQ", cfg.get("MASTER_SEQ"), p["MASTER_SEQ"]),
        ("DATA_DIR", cfg.get("DATA_DIR"), p["DATA_DIR"]),
        ("SECTIONS_DIR", cfg_sections_dir, p["SECTIONS_DIR"]),
        ("SECTIONS_JSON", cfg.get("SECTIONS_JSON"), p["SECTIONS_JSON"]),
    )
    mismatches = ["%s: %r != %r" % (k, a, b) for k, a, b in pairs if a != b]
    facts["paths_mismatches"] = mismatches
    checks["paths_match"] = "PASS" if not mismatches else "FAIL"

    # 13. char_mesh（SkeletalMesh + skeleton 路径非空）
    want = None
    try:
        mesh = (unreal.load_asset(cfg["CHAR_MESH"])
                if EAL.does_asset_exist(cfg["CHAR_MESH"]) else None)
        if isinstance(mesh, unreal.SkeletalMesh):
            want = mesh.get_editor_property("skeleton").get_path_name()
        checks["char_mesh"] = "PASS" if want else "FAIL"
    except Exception as exc:
        notes["char_mesh_error"] = repr(exc)
        checks["char_mesh"] = "FAIL"
    facts["target_skeleton"] = want
    facts["char_mesh"] = cfg["CHAR_MESH"]

    # 14. dance_assets（12 支、骨架 == 目标、sequence_length > 0）
    try:
        dance_paths = ["%s/%s" % (cfg["RETARGETED_PATH"],
                                  src.rsplit("/", 1)[-1])
                       for src in cfg["SOURCE_ANIMS"]]
        bad = []
        for dp in dance_paths:
            if not EAL.does_asset_exist(dp):
                bad.append((dp, "MISSING"))
                continue
            try:
                a = unreal.load_asset(dp)
                sk = a.get_editor_property("skeleton").get_path_name()
                ln = float(a.get_editor_property("sequence_length"))
            except Exception:
                sk, ln = None, 0.0
            if (not want) or sk != want or ln <= 0:
                bad.append((dp, "skeleton=%s len=%s" % (sk, ln)))
        facts["dance_count"] = len(dance_paths)
        facts["dance_expected"] = 12
        facts["bad_dances"] = bad[:8]
        checks["dance_assets"] = (
            "PASS" if (not bad and len(dance_paths) == 12 and want) else "FAIL")
    except Exception as exc:
        notes["dance_assets_error"] = repr(exc)
        checks["dance_assets"] = "FAIL"

    # 15/16. stage_map / retargeter
    try:
        checks["stage_map"] = ("PASS" if EAL.does_asset_exist(cfg["STAGE_MAP"])
                              else "FAIL")
    except Exception as exc:
        notes["stage_map_error"] = repr(exc)
        checks["stage_map"] = "FAIL"
    try:
        checks["retargeter"] = ("PASS" if EAL.does_asset_exist(cfg["RTARGETER"])
                               else "FAIL")
    except Exception as exc:
        notes["retargeter_error"] = repr(exc)
        checks["retargeter"] = "FAIL"

    # 17. ude_row_structs（两个 /Script/UnrealDanceEditor.*Row 可 load）
    try:
        structs = ("/Script/UnrealDanceEditor.MusicBarRow",
                   "/Script/UnrealDanceEditor.MotionBlockRow")
        missing_structs = [s for s in structs
                           if unreal.load_object(None, s) is None]
        facts["missing_row_structs"] = missing_structs
        checks["ude_row_structs"] = "PASS" if not missing_structs else "FAIL"
    except Exception as exc:
        notes["ude_row_structs_error"] = repr(exc)
        checks["ude_row_structs"] = "FAIL"

    # 18. required_cfg_keys（含 CONTRACT.REQUIRED_CFG_KEYS 全部且值非空）
    missing_keys = []
    for k in CONTRACT.REQUIRED_CFG_KEYS:
        v = cfg.get(k, None)
        if v is None or (isinstance(v, (str, bytes, list, tuple, dict))
                         and len(v) == 0):
            missing_keys.append(k)
    facts["missing_cfg_keys"] = missing_keys
    checks["required_cfg_keys"] = "PASS" if not missing_keys else "FAIL"

    # 19. audio_duplicates（先判目录再 list_assets；异常 = FAIL，正常 = PASS）
    try:
        dup_dir = "/Game/MV/Music/%s" % song
        if EAL.does_directory_exist(dup_dir):
            hits = [str(x) for x in
                    EAL.list_assets(dup_dir, recursive=True)]
        else:
            hits = []
        facts["audio_duplicate_dir"] = dup_dir
        facts["audio_duplicate_hits"] = len(hits)
        facts["audio_duplicate_candidates"] = hits[:8]
        notes["audio_duplicates_reviewed"] = (
            "疑似重复导入音频命中 %d 个（仅登记，不阻断）" % len(hits))
        checks["audio_duplicates"] = "PASS"
    except Exception as exc:
        facts["audio_duplicate_hits"] = -1
        notes["audio_duplicates_error"] = repr(exc)
        checks["audio_duplicates"] = "FAIL"

    # 兜底：只保留 19 个固定键，等级只允许 PASS / FAIL（INFO/WARN 全进 notes）
    fixed = CONTRACT.audit_checks_template()
    for k in CONTRACT.REQUIRED_AUDIT_CHECKS:
        v = str(checks.get(k, "FAIL")).upper()
        fixed[k] = "PASS" if v == "PASS" else "FAIL"
    return fixed, facts, notes


def write_envelope(stem, generator, payload, checks, required, sources,
                   run_complete, full_coverage, run_id, run_start,
                   include_out=False, force_fail=False):
    """组装最终 payload（含 checks / notes / out）→ 同时写 .txt + .json。

    verdict / counts 一律由 CONTRACT.levels_verdict 现场重算，不采信自报值；
    .txt 仅是人类可读摘要并明确「以 .json 为准」。
    sources 只登记真实存在的绝对路径文件。
    """
    final = dict(payload)
    final["checks"] = dict(checks)
    final["notes"] = dict(payload.get("notes") or {})
    # 保证 payload 全是可 JSON 序列化对象（digest 与落盘口径一致）
    final = json.loads(json.dumps(final, ensure_ascii=False, default=str))

    verdict, counts, problems = CONTRACT.levels_verdict(
        checks, required, strict_warn=True)
    if problems:
        verdict = mv_report.VERDICT_FAIL
    if force_fail:
        verdict = mv_report.VERDICT_FAIL

    json_guess = CONTRACT.envelope_path_from_txt(
        mv_log.report_path(stem + ".txt"))
    if include_out:
        final["out"] = json_guess

    lines = [
        "generator=%s stem=%s" % (generator, stem),
        "本文件仅为人类可读摘要；结论与完整数据一律以同名 .json 为准。",
        "run_id=%s run_start_epoch=%.6f" % (run_id, float(run_start)),
        "verdict=%s counts=%s" % (
            verdict, json.dumps(counts, ensure_ascii=False, sort_keys=True)),
        "run_complete=%s full_coverage=%s" % (run_complete, full_coverage),
        "",
        "[checks]",
    ]
    for k in sorted(final["checks"]):
        lines.append("  %-46s %s" % (k, final["checks"][k]))
    if problems:
        lines.append("")
        lines.append("[levels_verdict problems]")
        for x in problems:
            lines.append("  - %s" % x)
    lines.append("")
    lines.append("[notes]")
    for k in sorted(final["notes"]):
        lines.append("  %s = %s" % (
            k, json.dumps(final["notes"][k], ensure_ascii=False,
                          default=str)))
    lines.append("")
    lines.append("[sources]")
    for s in sources:
        lines.append("  %s" % s)

    txt_path = mv_log.write_report(stem + ".txt", "\n".join(lines) + "\n")
    json_path = CONTRACT.envelope_path_from_txt(txt_path)
    if include_out:
        final["out"] = json_path

    mv_report.write_report(
        json_path, final, generator=generator, verdict=verdict,
        counts=counts, run_complete=bool(run_complete),
        full_coverage=bool(full_coverage), run_id=run_id,
        sources=list(sources))
    return json_path, verdict, counts, problems


def main():
    """返回 bool；不 raise SystemExit。"""
    RUN_ID = uuid.uuid4().hex[:16]
    RUN_START = time.time()

    log("=" * 60)
    log("batch config=%s run_id=%s run_start=%.3f" %
        (BATCH_FILE, RUN_ID, RUN_START))

    base = dict(SINGLE.CONFIG)   # 循环外只取一次
    all_songs = [e["song"] for e in BATCH["songs"]]
    by_song = {e["song"]: e for e in BATCH["songs"]}
    excluded = [dict(x) for x in (BATCH.get("excluded") or [])]
    audit_cfg = dict(BATCH.get("audit") or {})
    audit_cfg.setdefault("max_duration_drift_frames", 2)
    audit_cfg.setdefault(
        "known_cameras",
        ["MV_Cam_Wide", "MV_Cam_Close", "MV_Cam_Side", "MV_Cam_High"])
    default_bpm = int(BATCH.get("default_bpm", 120))
    log("candidates=%d excluded=%d default_bpm=%d" %
        (len(all_songs), len(excluded), default_bpm))

    audit_required = tuple("%s::%s" % (s, k)
                           for s in all_songs
                           for k in CONTRACT.REQUIRED_AUDIT_CHECKS)

    audit = {}
    flat = {}
    eligible = []
    excluded_reasons_ok = all(
        bool(str(x.get("reason") or "").strip()) for x in excluded)
    audit_notes = {
        "default_bpm": default_bpm,
        "max_duration_drift_frames": int(audit_cfg["max_duration_drift_frames"]),
        "excluded": [dict(x) for x in excluded],
        "excluded_reasons_all_nonempty": bool(excluded_reasons_ok),
    }

    phase1_complete = False
    phase2_complete = False

    # ---- 阶段 1：只读体检（必须先于任何生成动作） --------------------------
    try:
        for entry in BATCH["songs"]:
            song = entry["song"]
            try:
                checks, facts, snotes = audit_song(
                    entry, base, audit_cfg, default_bpm)
            except Exception as exc:
                checks = CONTRACT.audit_checks_template()
                facts = {}
                snotes = {"audit_exception": repr(exc)}
            ok = bool(CONTRACT.eligible_of(checks))
            audit[song] = {"checks": dict(checks), "facts": facts,
                           "notes": snotes, "eligible": ok}
            for k, v in checks.items():
                flat["%s::%s" % (song, k)] = v
            if ok:
                eligible.append(song)
            nfail = sum(1 for v in checks.values() if v == "FAIL")
            log("AUDIT %s -> %s (FAIL=%d)" %
                (song, "PASS" if ok else "FAIL", nfail))
        phase1_complete = True
    except Exception as exc:
        audit_notes["phase1_exception"] = repr(exc)
        log("PHASE1 EXCEPTION %r" % exc)

    # 缺键兜底：任何未体检到的候选都按全 FAIL 记入，保证 envelope 一定完整
    for song in all_songs:
        if song not in audit:
            c = CONTRACT.audit_checks_template()
            audit[song] = {"checks": dict(c), "facts": {},
                           "notes": {"audit_exception": "phase1 did not cover"},
                           "eligible": False}
            log("AUDIT %s -> FAIL (FAIL=%d)" % (song, len(c)))
    for key in audit_required:
        flat.setdefault(key, "FAIL")

    audit_payload = {
        "config": BATCH_FILE,
        "run_id": RUN_ID,
        "run_start_epoch": RUN_START,
        "songs": audit,
        "excluded": [dict(x) for x in excluded],
        "notes": audit_notes,
    }

    section_paths = [CONTRACT.sections_abs_path(
        CONTRACT.derive_config(base, e, default_bpm)["SECTIONS_JSON"])
        for e in BATCH["songs"]]
    fixed_sources = _existing_abs(
        [BATCH_FILE, BASE_CFG_FILE] + section_paths)
    audit_sources = list(fixed_sources)

    # 异常也要保证 ContentAudit envelope 一定写出（写出后立刻带外复核）
    audit_path = ""
    audit_verify_problems = ["ContentAudit 报告未写出"]
    try:
        audit_path, _av, _ac, _ap = write_envelope(
            CONTRACT.AUDIT_REPORT_STEM, "ContentAudit",
            audit_payload, flat, audit_required, audit_sources,
            bool(phase1_complete), bool(len(audit) == len(all_songs)),
            RUN_ID, RUN_START)
        log("audit report -> %s" % audit_path)
        audit_verify_problems = list(mv_report.verify_report(
            audit_path, run_start=RUN_START,
            require_checks=True, require_sources=True))
        for x in _ap:
            audit_verify_problems.append("levels_verdict: %s" % x)
    except Exception as exc:
        audit_verify_problems = ["ContentAudit 写出/自验异常: %r" % exc]
        log("AUDIT REPORT FAILED %r" % exc)

    # ---- 阶段 2：只为 eligible 的歌生成 --------------------------------------
    results = {}
    single_ok_by_song = {}
    disk_ok_by_song = {}
    try:
        for song in eligible:
            entry = by_song[song]
            cfg = CONTRACT.derive_config(base, entry, default_bpm)
            p = CONTRACT.derive_paths(song)
            gen_ok = False
            err = None
            steps_snapshot = []
            failed_snapshot = []
            last_report = None
            try:
                _reset_single_state(cfg, p["TAG"])
                gen_ok = bool(SINGLE.main(
                    cfg=dict(cfg), cfg_file=BATCH_FILE, tag=p["TAG"],
                    run_id=RUN_ID, run_start=RUN_START))
                steps_snapshot = [
                    {"name": str(n), "ok": bool(o), "info": str(i)}
                    for n, o, i in mv_common.RESULTS]
                failed_snapshot = [str(n) for n, o, _ in mv_common.RESULTS
                                   if not o]
            except Exception as exc:
                gen_ok, err = False, repr(exc)
                failed_snapshot = ["uncaught_exception: %r" % exc]
                log("GENERATE %s EXCEPTION %r" % (song, exc))
            finally:
                # 先读 LAST_REPORT，再复位（复位会清掉 LAST_REPORT）
                last_report = (dict(SINGLE.LAST_REPORT)
                               if isinstance(getattr(SINGLE, "LAST_REPORT", None),
                                             dict) else None)
                _reset_single_state(base, None)

            report_path = ""
            if last_report and last_report.get("path"):
                report_path = os.path.abspath(str(last_report["path"]))
            single_problems = []
            if report_path and os.path.isfile(report_path):
                mt = os.path.getmtime(report_path)
                if mt < RUN_START - 2:
                    single_problems.append(
                        "单曲报告不是本次新写: mtime=%.3f < RUN_START-2" % mt)
                else:
                    single_problems += list(mv_report.verify_report(
                        report_path, run_start=RUN_START,
                        require_checks=True, require_sources=True))
                    single_data = _load_json(report_path)
                    if not isinstance(single_data, dict):
                        single_problems.append("单曲报告 JSON 不可解析")
                        single_data = None
                    if single_data is not None:
                        if single_data.get("run_id") != RUN_ID:
                            single_problems.append(
                                "单曲 run_id 与 RUN_ID 不一致: %r" %
                                single_data.get("run_id"))
                        if (last_report or {}).get("run_id") not in (None, RUN_ID):
                            single_problems.append(
                                "LAST_REPORT.run_id 与 RUN_ID 不一致")
                        sp = single_data.get("payload") or {}
                        sc = sp.get("checks") or {}
                        _sv, _sc, _sp = CONTRACT.levels_verdict(
                            sc, CONTRACT.REQUIRED_SINGLE_CHECKS,
                            strict_warn=True)
                        if _sp or _sv != mv_report.VERDICT_PASS:
                            single_problems.append(
                                "单曲 checks 不合规: %s" %
                                (_sp or ["verdict=%s" % _sv]))
                        if isinstance(sp.get("steps"), list):
                            steps_snapshot = sp["steps"]
                        if isinstance(sp.get("failed"), list):
                            failed_snapshot = [str(x) for x in sp["failed"]]
            else:
                single_problems.append(
                    "单曲报告不存在: %r (LAST_REPORT=%r)" %
                    (report_path, last_report))
            single_ok = not single_problems
            single_ok_by_song[song] = single_ok

            sec_abs = CONTRACT.sections_abs_path(cfg["SECTIONS_JSON"])
            try:
                truth = CONTRACT.disk_truth(song, sec_abs)
                disk = {
                    "sec_count": int(truth.get("sec_count", 0)),
                    "master_exists": bool(truth.get("master_exists", False)),
                    "tables": dict(truth.get("tables") or {}),
                }
                disk_problems = list(truth.get("problems") or [])
            except Exception as exc:
                disk = {"sec_count": 0, "master_exists": False, "tables": {}}
                disk_problems = ["disk_truth 异常: %r" % exc]
            disk_ok = not disk_problems
            disk_ok_by_song[song] = disk_ok

            facts = audit.get(song, {}).get("facts") or {}
            results[song] = {
                "ok": bool(gen_ok),
                "generated": True,
                "report_path": report_path,
                "master_seq": cfg["MASTER_SEQ"],
                "data_dir": cfg["DATA_DIR"],
                "music": cfg["MUSIC"],
                "sections": str(cfg["SECTIONS_JSON"]),
                "bpm": int(cfg["BPM"]),
                "bpm_placeholder": bool(facts.get("bpm_placeholder", False)),
                "bpm_source": str(facts.get("bpm_source", "unknown")),
                "disk": disk,
                "steps": steps_snapshot,
                "failed": failed_snapshot,
                "error": err,
                "run_id": RUN_ID,
                "config_source": BATCH_FILE,
                "sections_path": sec_abs,
                "paths": dict(p),
                "single_report_problems": list(single_problems),
                "disk_problems": list(disk_problems),
            }
            log("GENERATE %s -> %s" % (song, "PASS" if gen_ok else "FAIL"))
            for x in single_problems:
                log("  single_report::%s: %s" % (song, x))
            for x in disk_problems:
                log("  disk::%s: %s" % (song, x))
        phase2_complete = True
    except Exception as exc:
        phase2_complete = False
        log("PHASE2 EXCEPTION %r" % exc)

    # batch payload.songs 必须覆盖 batch_mv.json 全部候选（verify_bundle 会核对），
    # 但 excluded 中的歌绝不能混进 songs。
    songs_payload = {}
    for song in all_songs:
        if song in results:
            songs_payload[song] = results[song]
        else:
            cfg = CONTRACT.derive_config(base, by_song[song], default_bpm)
            facts = audit.get(song, {}).get("facts") or {}
            songs_payload[song] = {
                "ok": False,
                "generated": False,
                "report_path": "",
                "master_seq": cfg["MASTER_SEQ"],
                "data_dir": cfg["DATA_DIR"],
                "music": cfg["MUSIC"],
                "sections": str(cfg["SECTIONS_JSON"]),
                "bpm": int(cfg["BPM"]),
                "bpm_placeholder": bool(facts.get("bpm_placeholder", False)),
                "bpm_source": str(facts.get("bpm_source", "unknown")),
                "disk": {"sec_count": 0, "master_exists": False, "tables": {}},
                "steps": [],
                "failed": [],
                "error": "not eligible: ContentAudit FAIL，未进入生成阶段",
                "run_id": RUN_ID,
                "config_source": BATCH_FILE,
                "sections_path": CONTRACT.sections_abs_path(
                    cfg["SECTIONS_JSON"]),
                "paths": dict(CONTRACT.derive_paths(song)),
                "single_report_problems": [],
                "disk_problems": [],
            }

    # notes[song] 必须是 dict；占位 BPM 逐首显式标注 bpm_placeholder_documented
    batch_notes = {}
    for song in all_songs:
        ph = bool(songs_payload[song].get("bpm_placeholder"))
        item = {
            "bpm_placeholder": ph,
            "bpm_source": songs_payload[song].get("bpm_source"),
            "bpm_placeholder_documented": bool(ph),
        }
        if ph:
            item["bpm_note"] = (
                "段落表与 entry 均为 bpm=null，按 default_bpm=%d 生成 UDE "
                "节拍网格，属结构占位而非音乐分析结果" % default_bpm)
        batch_notes[song] = item
    batch_notes["excluded"] = [dict(x) for x in excluded]
    batch_notes["excluded_reasons_all_nonempty"] = bool(excluded_reasons_ok)
    if audit_verify_problems:
        batch_notes["audit_report_verify_problems"] = list(
            audit_verify_problems)

    # ---- 批量 checks：全 FAIL 模板起步，逐项现场重算 ------------------------
    checks = CONTRACT.batch_checks_template(all_songs, eligible)
    coverage_ok = (
        len(audit) == len(BATCH["songs"])
        and len(results) == len(eligible)
        and len(excluded) == len(BATCH.get("excluded", []))
    )
    checks["coverage"] = "PASS" if coverage_ok else "FAIL"
    checks["audit_report_verified"] = (
        "PASS" if not audit_verify_problems else "FAIL")
    for song in all_songs:
        checks["audit::%s" % song] = (
            "PASS" if audit[song]["eligible"] else "FAIL")
    for song in eligible:
        r = results.get(song) or {}
        checks["generate::%s" % song] = "PASS" if r.get("ok") else "FAIL"
        checks["single_report::%s" % song] = (
            "PASS" if single_ok_by_song.get(song) else "FAIL")
        checks["disk::%s" % song] = (
            "PASS" if disk_ok_by_song.get(song) else "FAIL")

    run_complete = bool(phase1_complete and phase2_complete)
    full_coverage = bool(
        (len(audit) == len(BATCH["songs"])) and
        (len(results) == len(eligible)))

    batch_sources = _existing_abs(
        [BATCH_FILE, BASE_CFG_FILE] + section_paths
        + [audit_path]
        + [results[s].get("report_path") for s in eligible])
    checks["batch_sources"] = (
        "PASS" if (batch_sources and
                   all(os.path.isfile(s) for s in batch_sources)) else "FAIL")

    required = CONTRACT.required_batch_checks(all_songs, eligible)
    verdict, counts, problems = CONTRACT.levels_verdict(
        checks, required, strict_warn=True)
    if problems:
        verdict = mv_report.VERDICT_FAIL
        batch_notes["levels_verdict_problems"] = list(problems)

    batch_payload = {
        "config": BATCH_FILE,
        "audit_report": audit_path,
        "run_id": RUN_ID,
        "run_start_epoch": RUN_START,
        "songs": songs_payload,
        "excluded": [dict(x) for x in excluded],
        "notes": batch_notes,
    }

    batch_path, verdict, counts, _wp = write_envelope(
        CONTRACT.BATCH_REPORT_STEM, "UDE_BatchMV",
        batch_payload, checks, required, batch_sources,
        run_complete, full_coverage, RUN_ID, RUN_START,
        include_out=True)
    log("batch report -> %s" % batch_path)
    for x in _wp:
        log("LEVELS PROBLEM: %s" % x)

    # PASS 时再做整包自验；FAIL 时跳过 verify_bundle 但报告已完整落盘
    if verdict == mv_report.VERDICT_PASS:
        bundle_problems = list(CONTRACT.verify_bundle(
            batch_path, run_start=RUN_START))
        if bundle_problems:
            for x in bundle_problems:
                log("BUNDLE PROBLEM: %s" % x)
            batch_notes["bundle_self_verify_problems"] = list(bundle_problems)
            batch_payload["notes"] = batch_notes
            # 降级为 FAIL 并完整重签落盘，绝不留下自相矛盾的 PASS 报告
            batch_path, verdict, counts, _wp2 = write_envelope(
                CONTRACT.BATCH_REPORT_STEM, "UDE_BatchMV",
                batch_payload, checks, required, batch_sources,
                run_complete, full_coverage, RUN_ID, RUN_START,
                include_out=True, force_fail=True)
            verdict = mv_report.VERDICT_FAIL
            log("batch report (downgraded) -> %s" % batch_path)

    log("VERDICT=%s" % verdict)
    return bool(verdict == mv_report.VERDICT_PASS)


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)

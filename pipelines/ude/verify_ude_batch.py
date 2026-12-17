# -*- coding: utf-8 -*-
"""UDE 批量 MV 独立外部验收器（宿主 Python 直接跑，纯 stdlib，不 import unreal）。

与 writer / 编排器完全解耦：不信任任何自报摘要，结论由唯一契约层
ude_batch_contract.verify_bundle 现场重算，再叠加四类「启动器做不到」的
独立证据（磁盘真值逐项、单曲 paths 模板、excluded 语义、epoch 时序）。

本轮修补两个 P0：
  * 存在即 PASS：改为逐 .uasset 内容判据（magic/size/类名信号/行名）
    + SEC 文件名集合与 sections[].id 逐项相等 + sha256/集合现场重算比对。
  * 自证循环：payload.paths == derive_paths(song) 只是必要条件之一，
    另读 batch_mv.json 的 music/sections 与 manny_mv.json 的真实 cfg 原值，
    并合并 CONTRACT.check_layout_registry 的双布局登记交叉验证。

四个动作:
    python verify_ude_batch.py --verify <UDE_BatchMV_result.json> \
        [--run-start EPOCH] [--content-root PATH] [--strict/--no-strict]
    python verify_ude_batch.py --selftest
    python verify_ude_batch.py --latest [--log-root PATH] [--run-start EPOCH]
    python verify_ude_batch.py --layout

输出统一 VERDICT=PASS / VERDICT=FAIL + 退出码 0 / 1。
"""
import argparse
import glob
import json
import os
import sys
import tempfile
import time

# 唯一契约层：路径派生 / 必检项 / verdict / 磁盘真值一律引用它，禁止另造口径。
HERE = os.path.dirname(os.path.abspath(__file__))
MV_SETUP = os.path.dirname(os.path.dirname(HERE))
for _p in (HERE, MV_SETUP):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import ude_batch_contract as CONTRACT
import mv_report

UA = None
_UA_IMPORT_ERROR = ""
try:
    import verify_ude_assets as UA
except Exception as _exc:  # pragma: no cover - 并行子代理尚未落盘时优雅降级
    UA = None
    _UA_IMPORT_ERROR = "%s: %s" % (type(_exc).__name__, _exc)


def _ua_module():
    """优先取契约层的注入点（--selftest 注入的假实现），否则用真实模块。"""
    return CONTRACT.get_ua_module() or UA


# --------------------------------------------------------------------------
# 通用读取 / 四类独立证据
# --------------------------------------------------------------------------
def _read_json(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f), []
    except Exception as exc:
        return None, ["不是完整 JSON: %s (%r)" % (path, exc)]


def _path_equiv(a, b, sections_root):
    """段落表路径按同一 base 归一后逐项相等（绝对路径 / 相对路径等价）。"""
    def norm(v):
        s = str(v)
        if not os.path.isabs(s):
            s = os.path.join(sections_root, s)
        return os.path.normcase(os.path.abspath(s))
    return norm(a) == norm(b)


def _independent_evidence(batch_path, *, run_start=None, content_root=None):
    """四类启动器无法做的独立证据；返回 problems（空 = 通过）。

    ⓪ verify_ude_assets.scan_asset 必须可用（import 失败 = 明确 FAIL）。
    ① payload.songs 每首 disk 与 CONTRACT.disk_truth 现场清点逐项一致：
       sec_count / master_exists / tables / sec_names / master_sha256，
       缺登记也算不符；并钉死「所有候选都必须 generated=True」。
    ② 打破自证循环：payload.paths == derive_paths(song) 保留但只是必要条件
       之一；另读 batch_mv.json 的 music/sections、manny_mv.json 的真实 cfg
       原值（LEGACY_MANNY_PATHS），合并 check_layout_registry 的 problems，
       并要求单曲/批量报告登记的 master_seq / data_dir / sections_path 与
       payload.paths 的 MASTER_SEQ / DATA_DIR / SECTIONS_JSON 逐项相等。
    ③ payload.excluded 每条 reason 非空，且该歌曲不得出现在 songs。
    ④ 批量报告 generated_epoch >= run_start - 2。
    """
    problems = []
    data, errs = _read_json(batch_path)
    if errs or not isinstance(data, dict):
        return ["独立证据: 批量报告不可读或顶层不是对象: %s"
                % ("; ".join(errs) if errs else "非对象")]

    payload = data.get("payload") or {}
    song_results = payload.get("songs") or {}
    if not isinstance(song_results, dict):
        return ["独立证据: payload.songs 不是对象"]
    songs = list(song_results.keys())
    excluded = payload.get("excluded") or []

    # ⓪ 内容判据模块（不能静默放行）
    ua = _ua_module()
    if ua is None or not hasattr(ua, "scan_asset"):
        problems.append(
            "独立证据⓪: %s 期望 verify_ude_assets.scan_asset 可 import"
            "（逐字节内容判据），实测不可用（%s）；disk_truth 内容判据"
            "一律 FAIL，不静默放行" % (batch_path, _UA_IMPORT_ERROR or "未 import"))

    # ② 外部真值：batch_mv.json / manny_mv.json / 双布局登记
    cfg_path = payload.get("config") or ""
    if cfg_path and os.path.isfile(cfg_path):
        cfg_data, cfg_errs = _read_json(cfg_path)
    else:
        cfg_data, cfg_errs = None, [
            "独立证据②: %s 缺 batch_mv.json 配置路径 %r" % (batch_path, cfg_path)]
    problems += cfg_errs
    config_dir = os.path.dirname(os.path.abspath(cfg_path)) if cfg_path else CONTRACT.HERE

    cfg_by_song = {}
    if isinstance(cfg_data, dict):
        for i, e in enumerate(cfg_data.get("songs") or []):
            if isinstance(e, dict) and isinstance(e.get("song"), str) and e.get("song"):
                cfg_by_song[e["song"]] = e
            else:
                problems.append(
                    "独立证据②: %s 的 songs[%d] 期望是含 song/music/sections "
                    "的对象，实测 %r" % (cfg_path, i, e))
    for name in songs:
        if name not in cfg_by_song:
            problems.append(
                "独立证据②: %s 期望登记 %s 的 music/sections 外部真值，"
                "实测缺条目" % (cfg_path, name))

    manny_path = os.path.join(config_dir, "manny_mv.json")
    manny_data, manny_errs = _read_json(manny_path)
    problems += ["独立证据②: %s" % x for x in manny_errs]
    if not isinstance(manny_data, dict):
        problems.append(
            "独立证据②: %s 期望是对象（LEGACY_MANNY_PATHS 真实 cfg 原值），"
            "实测 %r" % (manny_path, type(manny_data).__name__))
        manny_data = {}
    else:
        for key, want in CONTRACT.LEGACY_MANNY_PATHS.items():
            if key == "SECTIONS_DIR":
                got = "/Game/MV/Sequences/%s/Sections" % manny_data.get("MV_NAME")
            else:
                got = manny_data.get(key)
            if got != want:
                problems.append(
                    "独立证据②: %s[%s] 期望 legacy 登记值 %r，实测 %r"
                    "（配置路径漂移）" % (manny_path, key, want, got))

    # 配置目录自带 workflow/s01_preprod/examples 样本时以它为根（--selftest），否则用真实工程根
    sections_root = (config_dir
                     if os.path.isdir(os.path.join(config_dir, "workflow", "s01_preprod", "examples"))
                     else CONTRACT.MV_SETUP)
    if isinstance(cfg_data, dict) and isinstance(cfg_data.get("songs"), list) \
            and cfg_data["songs"]:
        batch_entries = cfg_data["songs"]
    else:
        batch_entries = list(songs)
    try:
        layout_problems = CONTRACT.check_layout_registry(
            base_cfg=manny_data if manny_data else None,
            batch_songs=batch_entries,
            config_dir=config_dir, sections_root=sections_root)
    except Exception as exc:
        layout_problems = ["check_layout_registry 异常: %r" % (exc,)]
    problems += ["独立证据②/布局登记: %s" % x for x in layout_problems]

    for song in songs:
        r = song_results.get(song) or {}
        if not isinstance(r, dict):
            problems.append("独立证据①: %s 的 songs 条目不是对象" % song)
            continue

        # ① 磁盘真值现场清点（含内容事实重算）
        if r.get("generated") is not True:
            problems.append("独立证据①: %s 未标记 generated=True"
                            "（疑似 --limit 跑一半 / 漏生成）" % song)
        sec_file = CONTRACT.sections_abs_path(
            r.get("sections") or CONTRACT.derive_paths(song)["SECTIONS_JSON"])
        truth = CONTRACT.disk_truth(song, sec_file, content_root=content_root)
        content = truth.get("content") or {}
        claimed = r.get("disk")
        if not isinstance(claimed, dict) or not claimed:
            problems.append("独立证据①: %s 缺 disk 登记，无法与现场清点比对" % song)
        else:
            for key in ("sec_count", "master_exists", "tables"):
                if key not in claimed:
                    problems.append("独立证据①: %s disk 缺键 %s，期望 %r，"
                                    "实测缺登记" % (song, key, truth.get(key)))
                elif claimed[key] != truth[key]:
                    problems.append("独立证据①: %s disk.%s=%r 与现场清点 %r 不一致"
                                    % (song, key, claimed[key], truth[key]))
            for key, want in (("sec_names", truth["sec_names"]),
                              ("master_sha256", content.get("master_sha256"))):
                if key not in claimed:
                    problems.append(
                        "独立证据①: %s disk 缺键 %s，期望登记现场重算值 %r，"
                        "实测缺登记（不许静默跳过）" % (song, key, want))
                elif claimed[key] != want:
                    problems.append(
                        "独立证据①: %s disk.%s=%r 与现场 %r 不一致"
                        "（期望 %r，实测 %r）"
                        % (song, key, claimed[key], want, want, claimed[key]))

        # ②a 真实配置 music / sections 外部真值（读不到就 FAIL）
        entry = cfg_by_song.get(song)
        sec_rel = ""
        if not isinstance(entry, dict):
            problems.append(
                "独立证据②: %s 在 %s 无 music/sections 登记，外部真值读不到"
                "（不许静默跳过）" % (song, cfg_path))
        else:
            music = str(entry.get("music") or "")
            sec_rel = str(entry.get("sections") or "")
            if not music:
                problems.append("独立证据②: %s[%s].music 为空，期望非空 /Game/ "
                                "音频路径，实测 %r" % (cfg_path, song, music))
            if not sec_rel:
                problems.append("独立证据②: %s[%s].sections 为空，期望段落表路径，"
                                "实测 %r" % (cfg_path, song, sec_rel))
            else:
                sec_abs = CONTRACT.sections_abs_path(sec_rel, sections_root)
                if not os.path.isfile(sec_abs):
                    problems.append(
                        "独立证据②: %s[%s].sections=%r，期望文件 %s 存在，"
                        "实测不存在" % (cfg_path, song, sec_rel, sec_abs))
            for field, cfg_field in (("music", "music"),
                                     ("sections", "sections")):
                got = r.get(field)
                if got is None:
                    problems.append(
                        "独立证据②: %s 的 payload.songs[%s] 缺 %s 登记，"
                        "期望 %r，实测缺登记（不许静默跳过）"
                        % (batch_path, song, field, entry.get(cfg_field)))
                elif cfg_field == "sections":
                    if not _path_equiv(got, sec_rel, sections_root):
                        problems.append(
                            "独立证据②: %s payload.songs[%s].sections=%r 与 "
                            "batch_mv.json 登记 %r 不一致（期望 %r，实测 %r）"
                            % (batch_path, song, got, sec_rel, sec_rel, got))
                elif str(got) != music:
                    problems.append(
                        "独立证据②: %s payload.songs[%s].music=%r 与 "
                        "batch_mv.json 登记 %r 不一致（期望 %r，实测 %r）"
                        % (batch_path, song, got, music, music, got))

        # ②b 单曲报告 payload.paths 逐键相等（保留，降级为必要条件之一）
        rp = r.get("report_path")
        if not rp or not os.path.isfile(rp):
            problems.append("独立证据②: %s 单曲报告不存在: %r" % (song, rp))
            continue
        sd, se = _read_json(rp)
        if se or not isinstance(sd, dict):
            problems.append("独立证据②: %s 单曲报告不可读: %s"
                            % (song, "; ".join(se) if se else "顶层不是对象"))
            continue
        sp = sd.get("payload") or {}
        paths = sp.get("paths")
        want = CONTRACT.derive_paths(song)
        if not isinstance(paths, dict):
            problems.append("独立证据②: %s 单曲报告缺 payload.paths，"
                            "期望 %r，实测 %r" % (song, sorted(want), paths))
            paths = {}
        for k, v in want.items():
            if k not in paths:
                problems.append("独立证据②: %s payload.paths 缺键 %s，"
                                "期望 %r，实测缺登记" % (song, k, v))
            elif paths[k] != v:
                problems.append("独立证据②: %s payload.paths[%s]=%r 与 "
                                "derive_paths %r 不一致（路径模板漂移）"
                                % (song, k, paths[k], v))
        extra = sorted(set(paths.keys()) - set(want.keys()))
        if extra:
            problems.append("独立证据②: %s payload.paths 多出未定义键: %s"
                            % (song, ", ".join(extra)))

        # ②c 真实 cfg 值 vs payload.paths：打破「同一 derive_paths 自证循环」
        # 单曲报告与批量报告都登记了真实 cfg 值；任一可读即必须逐项相等，
        # 两者都读不到 = FAIL（不许静默跳过）。
        for field, key in (("master_seq", "MASTER_SEQ"),
                           ("data_dir", "DATA_DIR")):
            expect = paths[key] if key in paths else want[key]
            sources = []
            if field in sp:
                sources.append(("单曲报告 %s" % rp, sp[field], expect))
            if field in r:
                sources.append(("批量报告 %s" % batch_path, r[field], want[key]))
            if not sources:
                problems.append(
                    "独立证据②: %s 的真实 cfg 值 %s 在单曲报告 %s 与批量报告 %s "
                    "均读不到，期望 %r（契约路径），实测缺登记（不许静默跳过）"
                    % (song, field, rp, batch_path, want[key]))
            for src, got, exp in sources:
                if got != exp:
                    problems.append(
                        "独立证据②: %s 的 %s=%r 与 payload.paths[%s]=%r "
                        "不一致（配置路径 ≠ 契约路径）；期望 %r，实测 %r"
                        % (song, src, got, key, exp, exp, got))
        sec_sources = []
        if "sections_path" in sp:
            sec_sources.append(("单曲报告 %s" % rp, sp["sections_path"],
                                paths.get("SECTIONS_JSON",
                                          want["SECTIONS_JSON"])))
        if "sections_path" in r:
            sec_sources.append(("批量报告 %s" % batch_path, r["sections_path"],
                                want["SECTIONS_JSON"]))
        if not sec_sources:
            problems.append(
                "独立证据②: %s 的 sections_path 在单曲报告 %s 与批量报告 %s "
                "均读不到，期望 %r，实测缺登记（不许静默跳过）"
                % (song, rp, batch_path, want["SECTIONS_JSON"]))
        for src, got, exp in sec_sources:
            if not _path_equiv(got, exp, sections_root):
                problems.append(
                    "独立证据②: %s 的 %s sections_path=%r 与契约 "
                    "SECTIONS_JSON=%r 不一致（期望 %r，实测 %r）"
                    % (song, src, got, exp, exp, got))

    # ③ excluded 语义
    for item in excluded:
        if not isinstance(item, dict):
            problems.append("独立证据③: excluded 条目不是对象: %r" % (item,))
            continue
        name = item.get("song")
        reason = str(item.get("reason") or "").strip()
        if not reason:
            problems.append("独立证据③: excluded %r 缺 reason" % name)
        if name and name in songs:
            problems.append("独立证据③: excluded %r 却出现在 songs 生成结果里" % name)

    # ④ 带外时序证据
    if run_start is not None:
        ep = data.get("generated_epoch")
        if not isinstance(ep, (int, float)) or isinstance(ep, bool):
            problems.append("独立证据④: 批量 generated_epoch 不是数值")
        elif float(ep) < float(run_start) - 2.0:
            problems.append("独立证据④: 批量 generated_epoch=%s 早于 "
                            "run_start-2=%s，不是本次输出"
                            % (ep, float(run_start) - 2.0))
    return problems


def verify_batch(path, *, run_start=None, content_root=None, strict=True):
    """完整验收 = 契约层现场重算 + 四类独立证据。空列表 = 通过。"""
    problems = []
    data, errs = _read_json(path)
    if errs or not isinstance(data, dict):
        return ["批量报告不可读或顶层不是对象，无法验收: %s"
                % ("; ".join(errs) if errs else "非对象")]
    try:
        problems += list(CONTRACT.verify_bundle(
            path, run_start=run_start, content_root=content_root, strict=strict))
    except Exception as exc:
        problems.append("契约层 verify_bundle 异常（畸形报告）: %r" % (exc,))
    problems += _independent_evidence(
        path, run_start=run_start, content_root=content_root)
    return problems


# --------------------------------------------------------------------------
# --selftest：完整假报告链 + 15 个原有负例 + 5 个新负例 + 1 个正例
# --------------------------------------------------------------------------
def _touch(path):
    """保留供负例自证使用；正例一律用带 magic + 内容信号的假资产。"""
    folder = os.path.dirname(os.path.abspath(path))
    if folder:
        os.makedirs(folder, exist_ok=True)
    with open(path, "wb"):
        pass


def _dump_json(path, data):
    folder = os.path.dirname(os.path.abspath(path))
    if folder:
        os.makedirs(folder, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write("\n")
    os.replace(tmp, path)


def _counts(checks):
    return mv_report.verdict_from_levels(
        list(checks.values()), strict_warn=True)[1]


def _sync_counts(data):
    checks = (data.get("payload") or {}).get("checks")
    if isinstance(checks, dict):
        data["counts"] = _counts(checks)


def _rewrite(ctx, which, mutator, *, resign=True):
    """改一份 envelope 并回写；resign=True 表示「懂行者改完重签」。"""
    if isinstance(which, tuple):
        _, song = which
        path, data = ctx["single_paths"][song], ctx["datas"]["single"][song]
    elif which == "batch":
        path, data = ctx["batch_path"], ctx["datas"]["batch"]
    else:
        path, data = ctx["audit_path"], ctx["datas"]["audit"]
    mutator(data, ctx)
    if resign:
        data["payload_sha256"] = mv_report.digest_of(data)
    _dump_json(path, data)


def _rewrite_cfg(ctx, mutator):
    cfg, errs = _read_json(ctx["config_path"])
    if not isinstance(cfg, dict) or errs:
        raise RuntimeError("selftest 配置不可读: %s" % errs)
    mutator(cfg)
    _dump_json(ctx["config_path"], cfg)


def _build_chain(work):
    """在 work 下造一条完整合法的假报告链（纯临时目录，不碰真实工程）。

    .uasset 全部带 C1832A9E magic + 类名/行名//Game/ 引用信号，且
    size >= MIN_ASSET_BYTES；不再用 0 字节空文件冒充正例。
    同时在 reports/ 下写 manny_mv.json / generic_mv.json /
    workflow/s01_preprod/examples/*.json，供 check_layout_registry 做外部真值交叉验证。
    """
    os.makedirs(work, exist_ok=True)
    content = os.path.join(work, "content")
    reports = os.path.join(work, "reports")
    os.makedirs(content, exist_ok=True)
    os.makedirs(reports, exist_ok=True)
    sec_root = os.path.join(reports, "workflow", "s01_preprod", "examples")
    os.makedirs(sec_root, exist_ok=True)

    t0 = time.time()
    run_start = t0 - 10.0
    rid = "ude_verify_selftest"
    songs = ["最初的翅膀", "秦王破阵歌", "青云之恋"]
    excluded_song = "最初的声音"

    src = os.path.join(reports, "source.txt")
    with open(src, "w", encoding="utf-8") as f:
        f.write("selftest source\n")

    # 段落表样本：batch 三首用 <song>.json；legacy 用 sections.json
    sections, truths = {}, {}
    for song in songs:
        sec_path = os.path.join(sec_root, "%s.json" % song)
        _dump_json(sec_path, {
            "song": song, "fps": 30,
            "sections": [{"id": "Intro", "cam": "MV_Cam_Wide"},
                         {"id": "Outro", "cam": "MV_Cam_Close"}],
        })
        sections[song] = sec_path
        p = CONTRACT.derive_paths(song)
        CONTRACT.write_selftest_uasset(
            CONTRACT.game_to_disk(p["MASTER_SEQ"], content))
        for name in ("DT_UDE_MusicBars", "DT_UDE_MotionBlocks"):
            CONTRACT.write_selftest_uasset(
                CONTRACT.game_to_disk("%s/%s" % (p["DATA_DIR"], name), content))
        sec_dir = CONTRACT.game_dir_to_disk(p["SECTIONS_DIR"], content)
        os.makedirs(sec_dir, exist_ok=True)
        for sid in ("SEC_Intro", "SEC_Outro"):
            CONTRACT.write_selftest_uasset(
                os.path.join(sec_dir, sid + ".uasset"))
        truths[song] = CONTRACT.disk_truth(song, sec_path, content_root=content)
    _dump_json(os.path.join(sec_root, "sections.json"), {
        "song": "彩虹节拍", "fps": 30,
        "sections": [{"id": "Intro"}, {"id": "Outro"}],
    })

    # 双布局登记的真实配置文件（临时副本）
    _dump_json(os.path.join(reports, "manny_mv.json"), {
        "MV_NAME": "彩虹节拍_Manny",
        "MASTER_SEQ": CONTRACT.LEGACY_MANNY_PATHS["MASTER_SEQ"],
        "DATA_DIR": CONTRACT.LEGACY_MANNY_PATHS["DATA_DIR"],
        "RETARGETED_PATH": CONTRACT.LEGACY_MANNY_PATHS["RETARGETED_PATH"],
        "SECTIONS_JSON": CONTRACT.LEGACY_MANNY_PATHS["SECTIONS_JSON"],
        "MUSIC": "/Game/MV/Music/彩虹节拍音频",
        "BPM": 128, "FPS": 30,
    })
    _dump_json(os.path.join(reports, "generic_mv.json"), {
        "MV_NAME": "MV_Generic",
        "MASTER_SEQ": CONTRACT.LEGACY_GENERIC_PATHS["MASTER_SEQ"],
        "DANCE_ANIM": CONTRACT.LEGACY_GENERIC_PATHS["DANCE_ANIM"],
        "CHAR_MESH": CONTRACT.LEGACY_GENERIC_PATHS["CHAR_MESH"],
        "STAGE_MAP": CONTRACT.LEGACY_GENERIC_PATHS["STAGE_MAP"],
    })

    # 批量配置（真实歌名 + 临时段落表登记）
    cfg_path = os.path.join(reports, "batch_mv.json")
    cfg = {
        "base_config": "manny_mv.json",
        "default_bpm": 120,
        "songs": [{"song": s, "music": "/Game/MV/Music/%s音频" % s,
                   "sections": "workflow/s01_preprod/examples/%s.json" % s,
                   "bpm": None} for s in songs],
        "excluded": [{"song": excluded_song,
                      "music": "/Game/MV/Music/最初的声音音频",
                      "reason": "缺段落表，未纳入批量生成"}],
    }
    _dump_json(cfg_path, cfg)

    # ContentAudit envelope
    audit_songs, audit_flat = {}, {}
    for s in songs:
        ac = {k: "PASS" for k in CONTRACT.REQUIRED_AUDIT_CHECKS}
        audit_songs[s] = {"checks": ac, "facts": {}, "eligible": True}
        for k, v in ac.items():
            audit_flat["%s::%s" % (s, k)] = v
    audit_payload = {"config": cfg_path, "songs": audit_songs,
                     "excluded": cfg["excluded"], "checks": audit_flat}
    audit_path = os.path.join(reports, CONTRACT.AUDIT_REPORT_STEM + ".json")
    audit_data = mv_report.write_report(
        audit_path, audit_payload, generator=CONTRACT.AUDIT_REPORT_STEM,
        verdict=mv_report.VERDICT_PASS, counts=_counts(audit_flat),
        run_complete=True, full_coverage=True,
        now=t0, run_id=rid, sources=[src])

    # 单曲 envelopes：payload 同时登记真实 cfg 值与 paths（供交叉验证）
    single_paths, single_datas = {}, {}
    for s in songs:
        sc = {k: "PASS" for k in CONTRACT.REQUIRED_SINGLE_CHECKS}
        p = CONTRACT.derive_paths(s)
        sp = {"song": s, "paths": dict(p), "checks": sc,
              "master_seq": p["MASTER_SEQ"],
              "data_dir": p["DATA_DIR"],
              "sections_path": sections[s]}
        rp = os.path.join(reports, p["SINGLE_REPORT_STEM"] + ".json")
        single_paths[s] = rp
        single_datas[s] = mv_report.write_report(
            rp, sp, generator=p["TAG"],
            verdict=mv_report.VERDICT_PASS, counts=_counts(sc),
            run_complete=True, full_coverage=True,
            now=t0, run_id=rid, sources=[src])

    # 批量 envelope：disk 登记现场重算的 sha256 / sec_names 等可重算事实
    eligible = list(songs)
    batch_checks = {
        k: "PASS" for k in CONTRACT.required_batch_checks(songs, eligible)}
    song_results = {}
    for s in songs:
        tr = truths[s]
        c = tr["content"]
        p = CONTRACT.derive_paths(s)
        song_results[s] = {
            "generated": True,
            "report_path": single_paths[s],
            "sections": sections[s],
            "sections_path": sections[s],
            "master_seq": p["MASTER_SEQ"],
            "data_dir": p["DATA_DIR"],
            "music": "/Game/MV/Music/%s音频" % s,
            "paths": dict(p),
            "disk": {"sec_count": tr["sec_count"],
                     "master_exists": tr["master_exists"],
                     "tables": dict(tr["tables"]),
                     "sec_names": list(tr["sec_names"]),
                     "master_sha256": c["master_sha256"]},
            "bpm_placeholder": (s == songs[0]),
        }
    notes = {songs[0]: {"bpm_placeholder_documented": True}}
    batch_payload = {"config": cfg_path, "audit_report": audit_path,
                     "songs": song_results, "excluded": cfg["excluded"],
                     "notes": notes, "checks": batch_checks}
    batch_path = os.path.join(reports, CONTRACT.BATCH_REPORT_STEM + ".json")
    batch_data = mv_report.write_report(
        batch_path, batch_payload, generator=CONTRACT.BATCH_REPORT_STEM,
        verdict=mv_report.VERDICT_PASS, counts=_counts(batch_checks),
        run_complete=True, full_coverage=True,
        now=t0, run_id=rid, sources=[src])

    return {
        "work": work, "content_root": content, "reports": reports,
        "batch_path": batch_path, "audit_path": audit_path,
        "single_paths": single_paths, "config_path": cfg_path,
        "sections": sections, "songs": songs,
        "excluded_song": excluded_song, "run_start": run_start, "t0": t0,
        "datas": {"batch": batch_data, "audit": audit_data,
                  "single": single_datas},
    }


def _neg(label, expect_contract, mutate, note=""):
    """expect_contract=False 表示该破坏本就不由 verify_bundle 覆盖，需独立证据层。"""
    return (label, bool(expect_contract), mutate, note)


def _negative_cases():
    C = CONTRACT
    return [
        _neg("① 篡改 verdict 不重签", True,
             lambda c: _rewrite(
                 c, "batch",
                 lambda d, x: d.update(verdict=mv_report.VERDICT_FAIL),
                 resign=False),
             "不重签会同时触发指纹不匹配与 verdict!=PASS（同因多检出，非牵连无关项）"),
        _neg("② 删一个必检项", True,
             lambda c: _rewrite(
                 c, "batch",
                 lambda d, x: (d["payload"]["checks"].pop("coverage", None),
                               _sync_counts(d))),
             "删 batch payload.checks['coverage'] 并重签/同步 counts，"
             "由 levels_verdict 的必检项齐全性检出"),
        _neg("③ 某首 checks 全改 INFO", True,
             lambda c: _rewrite(
                 c, ("single", c["songs"][0]),
                 lambda d, x: (d["payload"].__setitem__(
                     "checks",
                     {k: "INFO" for k in d["payload"]["checks"]}),
                     _sync_counts(d))),
             "注入点=单曲报告 payload.checks；verify_report 重算得 UNKNOWN 即拒"),
        _neg("④ run_complete=False", True,
             lambda c: _rewrite(
                 c, "batch", lambda d, x: d.update(run_complete=False))),
        _neg("⑤ full_coverage=False", True,
             lambda c: _rewrite(
                 c, "batch", lambda d, x: d.update(full_coverage=False))),
        _neg("⑥ generated_epoch 早于 run_start", True,
             lambda c: _rewrite(
                 c, "batch",
                 lambda d, x: d.update(generated_epoch=c["run_start"] - 50.0))),
        _neg("⑦ run_id 链不一致", True,
             lambda c: _rewrite(
                 c, "audit", lambda d, x: d.update(run_id="mismatched_run_id"))),
        _neg("⑧ 单曲报告缺失", True,
             lambda c: os.remove(c["single_paths"][c["songs"][0]])),
        _neg("⑨ SEC_* 数量与段落表不符", True,
             lambda c: os.remove(os.path.join(
                 C.game_dir_to_disk(
                     C.derive_paths(c["songs"][0])["SECTIONS_DIR"],
                     c["content_root"]),
                 "SEC_Outro.uasset")),
             "删除一个 SEC_*.uasset；disk_truth 与 claimed disk 比对两处同时检出"),
        _neg("⑩ 主序列 .uasset 缺失", True,
             lambda c: os.remove(C.game_to_disk(
                 C.derive_paths(c["songs"][0])["MASTER_SEQ"],
                 c["content_root"]))),
        _neg("⑪ paths 模板漂移", False,
             lambda c: _rewrite(
                 c, ("single", c["songs"][0]),
                 lambda d, x: d["payload"]["paths"].__setitem__(
                     "MASTER_SEQ",
                     "/Game/MV/Sequences/旧模板/MV_Master_Drift")),
             "verify_bundle 只重算 verdict/磁盘/必检项，不读单曲 payload.paths；"
             "该破坏可单独注入，由外部验收器独立证据② 逐键比对 derive_paths 检出"),
        _neg("⑫ excluded 缺 reason", True,
             lambda c: _rewrite(
                 c, "batch",
                 lambda d, x: d["payload"]["excluded"][0].update(reason=""))),
        _neg("⑬ 占位 BPM 未逐首标注", True,
             lambda c: _rewrite(
                 c, "batch",
                 lambda d, x: d["payload"]["notes"].pop(c["songs"][0], None))),
        _neg("⑭ sources 登记不存在的文件", True,
             lambda c: _rewrite(
                 c, "batch",
                 lambda d, x: d.update(
                     sources=[os.path.join(c["work"], "no_such_source.bin")]))),
        _neg("⑮ 候选集合与配置不一致", True,
             lambda c: _rewrite_cfg(c, lambda cfg: cfg["songs"].pop(0)),
             "改 batch 配置删掉一首候选；报告 songs 与现场读出配置不一致即拒"),

        # ---- 新增 5 个 P0 负例 ------------------------------------------
        _neg("⑯ master_seq 与 paths 矛盾", False,
             lambda c: _rewrite(
                 c, ("single", c["songs"][0]),
                 lambda d, x: d["payload"].__setitem__(
                     "master_seq", C.LEGACY_MANNY_PATHS["MASTER_SEQ"])),
             "真实 cfg 值 payload.master_seq 与 payload.paths.MASTER_SEQ 矛盾；"
             "验收器不再只比 derive_paths，独立证据② 读真实 cfg 值检出"),
        _neg("⑰ 0 字节资产", True,
             lambda c: C.write_selftest_uasset(
                 C.game_to_disk(
                     C.derive_paths(c["songs"][0])["MASTER_SEQ"],
                     c["content_root"]),
                 empty=True),
             "把主序列写回 0 字节空壳；disk_truth 的 size/magic 判据拒绝，"
             "且 master_sha256 与现场重算不符"),
        _neg("⑱ SEC 名字集合不符", True,
             lambda c: os.rename(
                 os.path.join(
                     C.game_dir_to_disk(
                         C.derive_paths(c["songs"][0])["SECTIONS_DIR"],
                         c["content_root"]),
                     "SEC_Outro.uasset"),
                 os.path.join(
                     C.game_dir_to_disk(
                         C.derive_paths(c["songs"][0])["SECTIONS_DIR"],
                         c["content_root"]),
                     "SEC_Wrong.uasset")),
             "文件名集合与 sections[].id 派生集合逐项不符，且 disk.sec_names 不符"),
        _neg("⑲ master_sha256 不符", False,
             lambda c: _rewrite(
                 c, "batch",
                 lambda d, x: d["payload"]["songs"][c["songs"][0]]["disk"]
                 .__setitem__("master_sha256", "0" * 64)),
             "篡改报告登记的 master_sha256；与现场 scan_asset 重算值不一致即拒"),
        _neg("⑳ check_layout_registry 路径漂移", False,
             lambda c: _dump_json(
                 os.path.join(os.path.dirname(c["config_path"]),
                              "manny_mv.json"),
                 dict(_read_json(os.path.join(
                     os.path.dirname(c["config_path"]),
                     "manny_mv.json"))[0],
                     MASTER_SEQ="/Game/UDE/MV_Manny/MV_UDE_Manny_DRIFT")),
             "改 manny_mv.json 的 MASTER_SEQ；check_layout_registry 与"
             "独立证据② 的 LEGACY_MANNY_PATHS 原值比对共同检出"),
    ]


def selftest():
    passed, total = 0, 0
    print("[SELFTEST] UDE 批量报告链自证：完整正例 + 常驻负例（纯临时目录）")
    cases = _negative_cases()
    CONTRACT.set_ua_module(CONTRACT.make_selftest_ua())
    try:
        with tempfile.TemporaryDirectory(prefix="ude_verify_batch_") as td:
            # ---- 正例：完整合法报告链（合法 magic + 内容信号）必须 problems == [] ----
            pos = _build_chain(os.path.join(td, "positive"))
            pos_problems = verify_batch(
                pos["batch_path"], run_start=pos["run_start"],
                content_root=pos["content_root"], strict=True)
            total += 1
            if pos_problems == []:
                passed += 1
                print("POSITIVE=PASS")
            else:
                print("POSITIVE=FAIL")
                for p in pos_problems:
                    print("  - %s" % p)

            # ---- 负例：逐个注入破坏，断言完整验收返回非空 problems ----
            for idx, (label, expect_contract, mutate, note) in enumerate(cases, 1):
                work = os.path.join(td, "case_%02d" % idx)
                ctx = _build_chain(work)
                mutate(ctx)
                contract_problems = CONTRACT.verify_bundle(
                    ctx["batch_path"], run_start=ctx["run_start"],
                    content_root=ctx["content_root"], strict=True)
                full_problems = verify_batch(
                    ctx["batch_path"], run_start=ctx["run_start"],
                    content_root=ctx["content_root"], strict=True)
                total += 1
                rejected = bool(full_problems)
                contract_ok = bool(contract_problems)
                ok = rejected and (contract_ok or not expect_contract)
                if ok:
                    passed += 1
                layer = "verify_bundle" if contract_ok else "独立证据层"
                print("  NEG %02d %-30s -> %s [%s]"
                      % (idx, label, "REJECTED" if ok else "NOT REJECTED", layer))
                if note:
                    print("     注: %s" % note)
                if not expect_contract and not contract_ok:
                    print("     分层说明: 该破坏的 verify_bundle problems 为空属预期，"
                          "未被静默跳过，由外部验收器独立证据检出")
                if not ok:
                    print("     [NEG NOT REJECTED] %s (full=%d contract=%d)"
                          % (label, len(full_problems), len(contract_problems)))
                    for p in full_problems[:5]:
                        print("       - %s" % p)
    finally:
        CONTRACT.set_ua_module(None)

    print("KNOWN_LIMIT=无密钥 SHA256；改完重签并对齐 mtime 仍可伪造，"
          "run_start/sources + 磁盘现场清点只是带外证据，不是密码学来源证明")
    print("SELFTEST=%d/%d" % (passed, total))
    print("VERDICT=%s" % ("PASS" if passed == total else "FAIL"))
    return 0 if passed == total else 1


# --------------------------------------------------------------------------
# --layout / --latest / CLI
# --------------------------------------------------------------------------
def _print_layout():
    """单独打印双布局登记与 check_layout_registry 结果（便于主代理取证）。"""
    def _default(o):
        if isinstance(o, (tuple, set, frozenset)):
            return list(o)
        return str(o)

    print(json.dumps(CONTRACT.ASSET_LAYOUT, ensure_ascii=False,
                     indent=2, default=_default))
    manny, errs = _read_json(CONTRACT.MANNY_CONFIG)
    for e in errs:
        print("  - %s" % e)
    if errs:
        probs = ["manny_mv.json 不可读，无法核对布局登记"]
    else:
        try:
            probs = list(CONTRACT.check_layout_registry(
                base_cfg=manny, batch_songs=None))
        except Exception as exc:
            probs = ["check_layout_registry 异常: %r" % (exc,)]
    for p in probs:
        print("  - %s" % p)
    label, note = CONTRACT.ua_status()
    print("UA_MODULE=%s (%s)" % (label, note))
    if label == "unavailable":
        print("UA_NOTE=内容判据模块不可用；--verify 时 disk_truth 一律判 FAIL，不静默放行")
    ok = not probs and not errs
    print("LAYOUT_REGISTRY=%s" % ("PASS" if ok else "FAIL"))
    print("VERDICT=%s" % ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


def _find_latest(log_root, run_start=None):
    """按 mtime 找本次运行新写的批量报告；兼容日期子目录与 MV_LOG_UNIQUE 前缀。"""
    stem = "*" + CONTRACT.BATCH_REPORT_STEM + ".json"
    patterns = [os.path.join(log_root, stem),
                os.path.join(log_root, "*", stem)]
    cands = []
    for pat in patterns:
        cands.extend(glob.glob(pat))
    cands = [p for p in cands if os.path.isfile(p)]
    if run_start is not None:
        cands = [p for p in cands
                 if os.path.getmtime(p) >= float(run_start) - 2.0]
    if not cands:
        return None
    return max(cands, key=os.path.getmtime)


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="UDE 批量 MV 独立外部验收器（纯 stdlib）")
    ap.add_argument("--verify", metavar="BATCH_JSON")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--latest", action="store_true")
    ap.add_argument("--layout", action="store_true")
    ap.add_argument("--run-start", type=float)
    ap.add_argument("--content-root")
    ap.add_argument("--log-root")
    grp = ap.add_mutually_exclusive_group()
    grp.add_argument("--strict", dest="strict", action="store_true")
    grp.add_argument("--no-strict", dest="strict", action="store_false")
    ap.set_defaults(strict=True)
    a = ap.parse_args(argv)

    if a.selftest:
        return selftest()
    if a.layout:
        return _print_layout()

    target = a.verify
    if a.latest:
        root = (a.log_root or os.environ.get("MV_LOG_ROOT")
                or CONTRACT.LOG_ROOT)
        found = _find_latest(root, run_start=a.run_start)
        if not found:
            print("  - 本次运行没有新写 %s.json（log_root=%s）"
                  % (CONTRACT.BATCH_REPORT_STEM, root))
            print("VERDICT=FAIL")
            return 1
        print("LATEST=%s" % found)
        target = found

    if not target:
        ap.print_help()
        return 2

    problems = verify_batch(target, run_start=a.run_start,
                            content_root=a.content_root, strict=a.strict)
    if problems:
        for p in problems:
            print("  - %s" % p)
        print("VERDICT=FAIL")
        return 1
    print("VERDICT=PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())

# -*- coding: utf-8 -*-
"""MV 管线统一报告契约（单一事实源）。

模块功能：定义 mv-report/v1 envelope 的写入、指纹校验与 reader，统一全仓报告结论口径。
背景：全仓报告曾有 5 套结论字段（verdict / ok_all / TOTAL= / RESULT= / DONE）、
3 套时间字段（generated 字符串 / generated_epoch / 文件名 mtime），以及至少
6 套各自内联的新鲜度判定。下游只能信 writer 自报摘要，形成假 PASS。

本模块把所有 writer 输出收敛成一份 envelope：

    schema, schema_version, generator, generated, generated_epoch, run_id,
    run_complete, full_coverage, verdict, counts, sources,
    payload, payload_sha256

约定：
- `verdict` 只有 PASS / FAIL / UNKNOWN 三值；UNKNOWN（无法确认）一律按 FAIL 处理。
- `payload_sha256` 覆盖除自身外的**全部**字段（含自报 verdict/counts/epoch），
  防止「改报告不重签」。
- 写入用 os.replace 原子落盘，杜绝半截写入冒充完整运行。
- reader 一律走 `verify_report()` / `verify_doctor_report()`，不再各写一套解析。

已知边界（不假装能防）：指纹是无密钥 SHA256，主动改完再重签并对齐文件 mtime
仍可伪造。`run_start` / `sources` 提供的是带外时序证据，不是密码学来源证明。
自证里会以 KNOWN_LIMIT 显式打印该边界，不计入 PASS 数。

CLI:
    python mv_report.py --selftest
    python mv_report.py --verify <report.json> [--run-start EPOCH]
                        [--expected-out PATH] [--allow-warn]
    python mv_report.py --doctor-report <BlenderWorkflow_*.json>
                        [--run-start EPOCH]
    python mv_report.py --latest-doctor-report <log_dir> --run-start EPOCH
输出统一 `VERDICT=PASS` / `VERDICT=FAIL`，退出码 0 / 1。
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import os
import re
import sys
import tempfile
import time
import uuid

REPORT_SCHEMA = "mv-report/v1"
SCHEMA_VERSION = 1

VERDICT_PASS = "PASS"
VERDICT_FAIL = "FAIL"
VERDICT_UNKNOWN = "UNKNOWN"
VERDICTS = (VERDICT_PASS, VERDICT_FAIL, VERDICT_UNKNOWN)

MAX_EPOCH_DRIFT = 300.0
DEFAULT_MAX_AGE = 72 * 3600.0
RUN_START_TOLERANCE = 2.0

ENVELOPE_KEYS = (
    "schema", "schema_version", "generator", "generated", "generated_epoch",
    "run_id", "run_complete", "full_coverage", "verdict", "counts",
    "sources", "payload", "payload_sha256",
)

# doctor 报告是历史格式（无 envelope），单独规定必须的检查项，避免早期
# 缺 fbx_export_contract / std_multimodel 的报告与完整版同样判 PASS。
DOCTOR_REQUIRED_CHECKS = ("fbx_export_contract", "std_multimodel")


# --------------------------------------------------------------------------
# 指纹
# --------------------------------------------------------------------------
def _canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), default=str)


def digest_of(data):
    """重算指纹：覆盖除 payload_sha256 外的全部字段（含自报摘要字段）。"""
    body = {k: v for k, v in data.items() if k != "payload_sha256"}
    return hashlib.sha256(_canonical(body).encode("utf-8")).hexdigest()


def resign(data, now=None):
    """仅供自证负例使用：把 epoch 按指定时刻重签（模拟懂行者伪造）。"""
    ts = float(now if now is not None else time.time())
    data["generated_epoch"] = ts
    data["generated"] = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))
    data["payload_sha256"] = digest_of(data)
    return data


# --------------------------------------------------------------------------
# writer
# --------------------------------------------------------------------------
def build_report(payload, *, generator, verdict, counts=None,
                 run_complete=True, full_coverage=True, now=None,
                 run_id=None, sources=None):
    ts = float(now if now is not None else time.time())
    if verdict not in VERDICTS:
        raise ValueError("未知 verdict: %r（只允许 %s）" % (verdict, "/".join(VERDICTS)))
    data = {
        "schema": REPORT_SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "generator": str(generator),
        "generated": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts)),
        "generated_epoch": ts,
        "run_id": str(run_id or uuid.uuid4().hex[:16]),
        "run_complete": bool(run_complete),
        "full_coverage": bool(full_coverage),
        "verdict": verdict,
        "counts": dict(counts or {}),
        "sources": [str(s) for s in (sources or [])],
        "payload": payload,
    }
    data["payload_sha256"] = digest_of(data)
    return data


def _atomic_write_json(path, data):
    folder = os.path.dirname(os.path.abspath(path)) or "."
    os.makedirs(folder, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".mvreport_", suffix=".tmp", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            json.dump(data, f, ensure_ascii=False, indent=2, sort_keys=True)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.isfile(tmp):
            os.remove(tmp)


def write_report(path, payload, *, generator, verdict, counts=None,
                 run_complete=True, full_coverage=True, now=None,
                 run_id=None, sources=None):
    data = build_report(
        payload, generator=generator, verdict=verdict, counts=counts,
        run_complete=run_complete, full_coverage=full_coverage, now=now,
        run_id=run_id, sources=sources,
    )
    _atomic_write_json(path, data)
    return data


def emit_step_results(path, steps, *, generator, run_complete=True,
                      now=None, run_id=None, sources=None):
    """把步骤结果写成 mv-report/v1；步骤缺失或含 UNKNOWN 一律不判 PASS。"""
    levels = []
    payload_steps = []
    for raw in (steps or []):
        item = dict(raw or {})
        level = str(item.get("status", "UNKNOWN")).upper()
        levels.append(level)
        payload_steps.append({
            "name": str(item.get("name", "<unnamed>")),
            "status": level,
            "detail": item.get("detail", ""),
        })
    verdict, counts = verdict_from_levels(levels)
    counts["UNKNOWN"] = levels.count("UNKNOWN")
    return write_report(
        path, {"steps": payload_steps}, generator=generator, verdict=verdict,
        counts=counts,
        run_complete=bool(run_complete) and verdict == VERDICT_PASS,
        now=now, run_id=run_id, sources=sources)


def verdict_from_levels(levels, *, strict_warn=True):
    """从检查项等级推导 verdict；空输入 = 无法确认，绝不返回 PASS。"""
    items = list(levels or [])
    if not items:
        return VERDICT_UNKNOWN, {"PASS": 0, "WARN": 0, "FAIL": 0, "INFO": 0}
    norm = [str(x).upper() for x in items]
    counts = {k: norm.count(k) for k in ("PASS", "WARN", "FAIL", "INFO")}
    if counts["FAIL"]:
        return VERDICT_FAIL, counts
    if counts["WARN"]:
        # strict_warn=True：WARN 即不通过；False：允许已知质量 WARN，
        # 但仍要求至少一项 PASS，否则是「无法确认」而不是成功。
        if strict_warn:
            return VERDICT_FAIL, counts
        return (VERDICT_PASS if counts["PASS"] else VERDICT_UNKNOWN), counts
    if counts["PASS"] == 0:
        return VERDICT_UNKNOWN, counts
    return VERDICT_PASS, counts


# --------------------------------------------------------------------------
# reader / verifier
# --------------------------------------------------------------------------
def _fallback_verdict(path):
    """旧格式报告一律按 UNKNOWN 处理，不允许当成通过证据。"""
    return ("旧格式报告（缺 %s envelope），verdict=UNKNOWN，不能当通过证据: %s"
            % (REPORT_SCHEMA, path))


def verify_report(path, *, now=None, max_age_seconds=DEFAULT_MAX_AGE,
                  run_start=None, strict_warn=True, expected_out=None,
                  require_sources=False, require_checks=False):
    """逐项重算报告，返回 problems（空列表 = 通过）。任何无法确认都进 problems。"""
    problems = []
    if not os.path.isfile(path):
        return ["报告不存在: %s" % path]
    ts_now = float(now if now is not None else time.time())
    mt = os.path.getmtime(path)
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except Exception as exc:
        return ["报告不是完整 JSON（半截写入 / 损坏）: %s" % exc]
    if not isinstance(data, dict):
        return ["报告顶层不是对象: %s" % path]

    missing = [k for k in ENVELOPE_KEYS if k not in data]
    if missing:
        return ["%s；缺字段: %s" % (_fallback_verdict(path), ", ".join(missing))]
    if data.get("schema") != REPORT_SCHEMA or data.get("schema_version") != SCHEMA_VERSION:
        problems.append("schema/schema_version 不匹配: %r / %r（要求 %s / %s）"
                        % (data.get("schema"), data.get("schema_version"),
                           REPORT_SCHEMA, SCHEMA_VERSION))

    if digest_of(data) != data.get("payload_sha256"):
        problems.append("指纹不匹配：报告字段被改动但没有重签（或重签口径不一致）")

    ep = data.get("generated_epoch")
    if not isinstance(ep, (int, float)) or isinstance(ep, bool):
        problems.append("generated_epoch 不是数值，无法做新鲜度判定")
    else:
        ep = float(ep)
        if abs(ep - mt) > MAX_EPOCH_DRIFT:
            problems.append("generated_epoch 与文件 mtime 偏差 %.0fs > %.0fs（时间证据不一致）"
                            % (abs(ep - mt), MAX_EPOCH_DRIFT))
        if ep > ts_now + 60:
            problems.append("报告 generated_epoch 在未来")
        if run_start is not None and ep < float(run_start) - RUN_START_TOLERANCE:
            problems.append("报告 generated_epoch 早于本次运行起点，不是本次输出")
    if mt > ts_now + 60:
        problems.append("报告文件 mtime 在未来")
    if ts_now - mt > max_age_seconds:
        problems.append("报告已过期（%.1fh > %.1fh）"
                        % ((ts_now - mt) / 3600.0, max_age_seconds / 3600.0))
    if run_start is not None and mt < float(run_start) - RUN_START_TOLERANCE:
        problems.append("报告文件不是本次运行新写（mtime 早于 run_start）")

    if data.get("run_complete") is not True:
        problems.append("run_complete != True：可能是半途运行 / 局部覆盖")
    if data.get("full_coverage") is not True:
        problems.append("full_coverage != True：可能是 --limit 跑一半的产物")

    verdict = data.get("verdict")
    if verdict not in VERDICTS:
        problems.append("verdict 非法: %r" % verdict)
    elif verdict != VERDICT_PASS:
        problems.append("verdict=%s（UNKNOWN / FAIL 一律按不通过处理）" % verdict)

    counts = data.get("counts")
    if not isinstance(counts, dict):
        problems.append("counts 不是对象")
        counts = {}
    for key in ("FAIL", "ERROR"):
        if counts.get(key, 0):
            problems.append("counts.%s=%s：FAIL/ERROR 不得出现在通过报告里" % (key, counts[key]))
    if strict_warn and counts.get("WARN", 0):
        problems.append("counts.WARN=%s 且未显式放宽 WARN" % counts["WARN"])

    payload = data.get("payload")
    if isinstance(payload, dict) and isinstance(payload.get("checks"), dict):
        derived, recomputed = verdict_from_levels(
            payload["checks"].values(), strict_warn=strict_warn)
        for key in ("PASS", "WARN", "FAIL", "INFO"):
            if key in counts and counts[key] != recomputed[key]:
                problems.append("counts.%s=%s 与 payload.checks 重算值 %s 不一致"
                                % (key, counts[key], recomputed[key]))
        if derived == VERDICT_UNKNOWN and verdict == VERDICT_PASS:
            problems.append("payload.checks 没有任何 PASS 项，不能判 PASS")
        if expected_out is not None and payload.get("out") is not None:
            if not os.path.normcase(os.path.abspath(str(payload["out"]))) == \
                    os.path.normcase(os.path.abspath(str(expected_out))):
                problems.append("payload.out 与本次成片不一致: %s != %s"
                                % (payload["out"], expected_out))
    elif require_checks:
        problems.append("报告 payload 缺 checks 明细，无法重算结论")

    sources = data.get("sources") or []
    if require_sources and not sources:
        problems.append("report 未登记任何来源文件，无法核对源文件时序")
    for src in sources:
        src = str(src)
        if not os.path.isfile(src):
            problems.append("报告登记的来源文件不存在: %s" % src)
        elif os.path.getmtime(src) > mt + MAX_EPOCH_DRIFT:
            problems.append("来源文件比报告还新（报告可能过期）: %s" % src)
    return problems


def verify_doctor_report(path, *, run_start=None, now=None,
                         max_age_seconds=DEFAULT_MAX_AGE, expected_root=None):
    """校验 doctor 历史格式报告：不能只信 stdout 的 VERDICT=PASS。

    doctor 报告是旧格式（无 envelope / 指纹），因此额外用三类独立证据加固：
    `generated` 与文件 mtime 的偏差（挡住旧报告 touch 复活）、
    `checks[].level` 与 `counts` 的重算自洽、`root` 与本次工程一致。
    仍无法防「懂行者同时改 generated 并对齐 mtime」，属已知边界。
    """
    problems = []
    if not os.path.isfile(path):
        return ["doctor 报告不存在: %s" % path]
    ts_now = float(now if now is not None else time.time())
    mt = os.path.getmtime(path)
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except Exception as exc:
        return ["doctor 报告不是完整 JSON: %s" % exc]
    if not isinstance(data, dict):
        return ["doctor 报告顶层不是对象"]
    if expected_root is not None:
        rep_root = str(data.get("root") or "")
        if not rep_root or os.path.normcase(os.path.abspath(rep_root)) != \
                os.path.normcase(os.path.abspath(str(expected_root))):
            problems.append("doctor 报告 root 与本次工程不一致: %r != %r"
                            % (rep_root, expected_root))
    gen = data.get("generated")
    if not gen:
        problems.append("doctor 报告缺 generated，无法核对报告内部时间")
    else:
        try:
            gen_epoch = time.mktime(time.strptime(str(gen), "%Y-%m-%d %H:%M:%S"))
            if abs(gen_epoch - mt) > MAX_EPOCH_DRIFT:
                problems.append("doctor 报告 generated 与文件 mtime 偏差 %.0fs"
                                "（旧报告被 touch 过？）" % abs(gen_epoch - mt))
            if gen_epoch > ts_now + 60:
                problems.append("doctor 报告 generated 在未来")
        except ValueError:
            problems.append("doctor 报告 generated 格式非法: %r" % gen)
    if data.get("verdict") != VERDICT_PASS:
        problems.append("doctor verdict=%r 不是 PASS" % data.get("verdict"))
    counts = data.get("counts") or {}
    if not isinstance(counts, dict):
        problems.append("doctor counts 不是对象")
        counts = {}
    if counts.get("WARN", 0) or counts.get("FAIL", 0):
        problems.append("doctor counts 含 WARN=%s FAIL=%s，strict 下不得放行"
                        % (counts.get("WARN", 0), counts.get("FAIL", 0)))
    if not counts.get("PASS", 0):
        problems.append("doctor counts.PASS=0，无法确认真的跑过检查")
    checks = data.get("checks")
    if not isinstance(checks, list) or not checks:
        problems.append("doctor 报告缺 checks 明细，无法重算 counts")
    else:
        levels = [str(c.get("level", "")) for c in checks if isinstance(c, dict)]
        recomputed = {k: levels.count(k) for k in ("PASS", "WARN", "FAIL", "INFO")}
        for key, value in recomputed.items():
            if key in counts and counts[key] != value:
                problems.append("doctor counts.%s=%s 与 checks 重算 %s 不一致"
                                % (key, counts[key], value))
    names = {str(c.get("name", "")) for c in (checks or [])
             if isinstance(c, dict)}
    for required in DOCTOR_REQUIRED_CHECKS:
        if required not in names:
            problems.append("doctor 报告缺关键检查项 %s（早期不完整版本）" % required)
    if run_start is not None and mt < float(run_start) - RUN_START_TOLERANCE:
        problems.append("doctor 报告不是本次门禁新写（mtime 早于 run_start）")
    if ts_now - mt > max_age_seconds:
        problems.append("doctor 报告已过期")
    return problems


def latest_doctor_report(log_dir, run_start=None):
    """按 mtime 取本次运行新写的最新 doctor 报告；找不到返回 None。

    `log_dir` 传日志根目录即可（同时兼容直接传某一天目录）；doctor 报告按
    日期分目录，且编排层可能用 MV_LOG_DATE 覆盖日期，不能只扫「今天」。
    """
    candidates = glob.glob(os.path.join(log_dir, "BlenderWorkflow_*.json"))
    candidates += glob.glob(os.path.join(log_dir, "*", "BlenderWorkflow_*.json"))
    candidates += glob.glob(os.path.join(log_dir, "*", "*", "BlenderWorkflow_*.json"))
    if run_start is not None:
        candidates = [p for p in candidates
                      if os.path.getmtime(p) >= float(run_start) - RUN_START_TOLERANCE]
    if not candidates:
        return None
    return max(candidates, key=os.path.getmtime)


def read_report(path, **kw):
    """reader 统一入口：返回 (payload, verdict, problems)。"""
    problems = verify_report(path, **kw)
    if problems:
        return None, VERDICT_UNKNOWN, problems
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)["payload"], VERDICT_PASS, []
    except Exception as exc:
        return None, VERDICT_UNKNOWN, ["读取报告失败: %s" % exc]


def cc5_import_problems(payload, role=None):
    """CC5Import_result.json 的语义校验（两个 reader 共用的单一事实源）。

    旧版 `cc5_pipeline.py` 只看 ok_all、`avatar_pipeline.py` 另写一套
    report_is_usable()，同一份报告出现两种判定；SKIP(已存在) 也会被当成
    本次导入证据。这里统一：全局 ok_all + shared_skeleton 必须真 True，
    且涉及的每个角色 status 必须以 OK 开头。
    """
    data = payload or {}
    problems = []
    if data.get("ok_all") is not True:
        problems.append("ok_all != True")
    if data.get("shared_skeleton") is not True:
        problems.append("shared_skeleton != True")
    roles = [r for r in (data.get("roles") or []) if isinstance(r, dict)]
    if not roles:
        problems.append("roles 为空，无法确认导入过任何角色")
    if role is not None:
        roles = [r for r in roles if r.get("role") == role]
        if not roles:
            problems.append("本角色 %s 没有导入记录" % role)
    for item in roles:
        status = str(item.get("status", ""))
        if not status.startswith("OK"):
            problems.append("%s status=%s（SKIP/WARN/FAIL 不算本次导入证据）"
                            % (item.get("role"), status))
    return problems


# --------------------------------------------------------------------------
# 常驻负例自证
# --------------------------------------------------------------------------
def selftest():
    with tempfile.TemporaryDirectory(prefix="mvreport_") as td:
        out = os.path.join(td, "report.json")
        src = os.path.join(td, "source.txt")
        with open(src, "w", encoding="utf-8") as f:
            f.write("source")
        payload = {
            "checks": {"a": "PASS", "b": "PASS", "c": "INFO"},
            "out": os.path.join(td, "movie.mp4"),
        }
        base_counts = {"PASS": 2, "WARN": 0, "FAIL": 0, "INFO": 1}
        base = build_report(payload, generator="selftest", verdict=VERDICT_PASS,
                            counts=base_counts, sources=[src])
        _atomic_write_json(out, base)
        mt = os.path.getmtime(out)
        t0 = time.time()

        # 正例：真报告必须通过
        good = verify_report(out, now=t0, run_start=mt - 1)
        passed = 0
        total = 0
        if good:
            return ["正例失败：真实报告被拒: %s" % good], 0, 1

        src_stat = os.stat(src)
        src_times = (src_stat.st_atime, src_stat.st_mtime)

        def case(name, mutate, *, now=None, utime=None, run_start=None,
                 strict_warn=True, expected_out=None, doctor=False):
            nonlocal passed, total
            total += 1
            data = json.loads(json.dumps(base))
            path = os.path.join(td, "case_%02d.json" % total)
            mutate(data, path)
            _atomic_write_json(path, data)
            if utime is not None:
                stamp = utime(t0, os.path.getmtime(path))
                os.utime(path, (stamp, stamp))
            if doctor:
                probs = verify_doctor_report(path, run_start=run_start, now=now or t0)
            else:
                probs = verify_report(path, now=now or t0, run_start=run_start,
                                      strict_warn=strict_warn,
                                      expected_out=expected_out)
            os.utime(src, src_times)  # 负例之间隔离，避免源文件时间戳污染后续用例
            if probs:
                passed += 1
            else:
                print("[REPORTSELFTEST] NEGATIVE NOT REJECTED: %s" % name, flush=True)

        # 1-4 改动不重签
        case("verdict 篡改不重签", lambda d, p: d.update(verdict=VERDICT_FAIL))
        case("payload 篡改不重签", lambda d, p: d["payload"]["checks"].update(a="FAIL"))
        case("counts 篡改不重签", lambda d, p: d["counts"].update(FAIL=0, WARN=9))
        case("epoch 篡改不重签", lambda d, p: d.update(generated_epoch=t0 + 99999))
        # 5-9 完整运行标记 / 覆盖度 / verdict 枚举
        case("缺 run_complete", lambda d, p: d.pop("run_complete"))
        case("run_complete=False + 重签", lambda d, p: (d.update(run_complete=False), resign(d)))
        case("full_coverage=False + 重签", lambda d, p: (d.update(full_coverage=False), resign(d)))
        case("verdict=UNKNOWN + 重签", lambda d, p: (d.update(verdict=VERDICT_UNKNOWN), resign(d)))
        case("verdict=FAIL + 重签", lambda d, p: (d.update(verdict=VERDICT_FAIL), resign(d)))
        # 10-14 文件级时序证据
        case("epoch 与 mtime 偏差", lambda d, p: resign(d),
             utime=lambda now, m: m - MAX_EPOCH_DRIFT * 4)
        case("未来报告", lambda d, p: resign(d, now=t0 + 7200),
             utime=lambda now, m: now + 7200)
        case("过期报告", lambda d, p: resign(d, now=t0 - DEFAULT_MAX_AGE - 7200),
             utime=lambda now, m: now - DEFAULT_MAX_AGE - 7200)
        case("源文件比报告新", lambda d, p: (resign(d), os.utime(src, (t0 + 7200, t0 + 7200))))
        case("不是本次新写", lambda d, p: resign(d), run_start=t0 + 60)
        # 15-18 结构 / 语义
        case("旧格式报告", lambda d, p: d.clear() or d.update({"ok_all": True}))
        case("checks 与 counts 不一致 + 重签",
             lambda d, p: (d["payload"]["checks"].update(c="FAIL"), resign(d)))
        case("WARN=1 且 verdict=PASS + 重签",
             lambda d, p: (d["counts"].update(WARN=1), resign(d)))
        case("out 与成片不配对", lambda d, p: resign(d),
             expected_out=os.path.join(td, "other.mp4"))
        # 19-20 doctor 报告专用
        def doctor_missing(d, p):
            d.update({
                "verdict": VERDICT_PASS,
                "counts": {"PASS": 60, "WARN": 0, "FAIL": 0, "INFO": 6},
                "checks": [{"name": "fbx_export_contract", "level": "PASS"}],
            })
        def doctor_warn(d, p):
            d.update({
                "verdict": VERDICT_PASS,
                "counts": {"PASS": 60, "WARN": 1, "FAIL": 0, "INFO": 6},
                "checks": [{"name": n, "level": "PASS"}
                           for n in DOCTOR_REQUIRED_CHECKS],
            })
        case("doctor 缺 std_multimodel", doctor_missing, doctor=True)
        case("doctor WARN=1", doctor_warn, doctor=True)

        # 已知边界：改完重签 + 对齐 mtime，无密钥指纹无法防。诚实标注，不计入 PASS。
        limit_path = os.path.join(td, "known_limit.json")
        forged = json.loads(json.dumps(base))
        forged["payload"]["song"] = "伪造的歌名"
        resign(forged, now=t0)
        _atomic_write_json(limit_path, forged)
        limit_accepted = not verify_report(limit_path, now=t0, run_start=t0 - 1)
        return [], passed, total, limit_accepted


def _cli_emit(problems, label):
    if problems:
        print("VERDICT=FAIL %s" % label)
        for p in problems:
            print("  - %s" % p)
        return 1
    print("VERDICT=PASS %s" % label)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="MV 管线统一报告契约")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--verify")
    ap.add_argument("--doctor-report")
    ap.add_argument("--latest-doctor-report", metavar="LOG_DIR")
    ap.add_argument("--run-start", type=float)
    ap.add_argument("--expected-out")
    ap.add_argument("--allow-warn", action="store_true")
    ap.add_argument("--require-sources", action="store_true")
    ap.add_argument("--require-checks", action="store_true")
    ap.add_argument("--root", help="doctor 报告必须属于这个工程根")
    ap.add_argument("--max-age-hours", type=float, default=DEFAULT_MAX_AGE / 3600.0)
    a = ap.parse_args(argv)
    max_age = a.max_age_hours * 3600.0

    if a.selftest:
        err, passed, total, *rest = selftest()
        if err:
            return _cli_emit(err, "REPORTSELFTEST")
        limit = rest[0] if rest else False
        print("KNOWN_LIMIT=%s（无密钥指纹：改完重签并对齐 mtime 无法防；"
              "run_start/sources 只是带外时序证据，不是密码学来源证明）" % limit)
        return _cli_emit([] if passed == total else
                         ["负例 %d/%d 被拒" % (passed, total)],
                         "REPORTSELFTEST RESULT=PASS (%d/%d)" % (passed, total))

    run_start = a.run_start
    if a.latest_doctor_report:
        path = latest_doctor_report(a.latest_doctor_report, run_start=run_start)
        if not path:
            return _cli_emit(["本次运行没有新写 doctor 报告（stdout 的 "
                              "VERDICT=PASS 不能替代落盘证据）"], "DOCTOR_REPORT")
        return _cli_emit(verify_doctor_report(path, run_start=run_start,
                                              max_age_seconds=max_age,
                                              expected_root=a.root),
                         "DOCTOR_REPORT %s" % os.path.basename(path))
    if a.doctor_report:
        return _cli_emit(verify_doctor_report(a.doctor_report,
                                              run_start=run_start,
                                              max_age_seconds=max_age,
                                              expected_root=a.root),
                         "DOCTOR_REPORT %s" % os.path.basename(a.doctor_report))
    if a.verify:
        return _cli_emit(verify_report(a.verify, run_start=run_start,
                                       strict_warn=not a.allow_warn,
                                       expected_out=a.expected_out,
                                       require_sources=a.require_sources,
                                       require_checks=a.require_checks,
                                       max_age_seconds=max_age),
                         "REPORT %s" % os.path.basename(a.verify))
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())

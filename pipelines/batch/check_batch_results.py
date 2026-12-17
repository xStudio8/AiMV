# -*- coding: utf-8 -*-
"""汇总 MV 批量生成/重开验证报告，输出 _batch_summary.json 与 _batch_summary.md。"""
from __future__ import print_function

import argparse
import datetime
import glob
import json
import os
import sys

EXPECTED = 12
STAGE_SUFFIX = "_stage_verify.json"
REOPEN_SUFFIX = "_reopen_verify.json"
JSON_OUT = "_batch_summary.json"
MD_OUT = "_batch_summary.md"


def default_log_dir():
    """本文件在 Scripts/MV/pipelines/batch/，向上四级即工程根。"""
    here = os.path.dirname(os.path.abspath(__file__))
    return os.path.normpath(os.path.join(here, "..", "..", "..", "..", "Saved", "MV", "Log"))


def _load_json(path):
    if not path:
        return None, None
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f), None
    except Exception as exc:
        return None, "报告读取/JSON 解析失败: %s" % exc


def _discover(log_dir):
    """非递归扫描 Saved/MV/Log 下的两份报告，按 song_id 配对。"""
    found = {}
    for suffix, key in ((STAGE_SUFFIX, "stage"), (REOPEN_SUFFIX, "reopen")):
        pattern = os.path.join(log_dir, "**", "*" + suffix)
        for path in sorted(glob.glob(pattern, recursive=True)):
            name = os.path.basename(path)
            song = name[:-len(suffix)]
            if not song or song.startswith("_"):
                continue
            found.setdefault(song, {"stage": None, "reopen": None})[key] = path
    return found


def _dict_list(value):
    return [x for x in (value or []) if isinstance(x, dict)]


def _evaluate(song, paths):
    reasons = []
    failures = []
    stage_data, stage_err = _load_json(paths.get("stage"))
    reopen_data, reopen_err = _load_json(paths.get("reopen"))

    missing_report = paths.get("stage") is None or paths.get("reopen") is None
    if paths.get("stage") is None:
        reasons.append("缺少 <song>_stage_verify.json 报告")
    if paths.get("reopen") is None:
        reasons.append("缺少 <song>_reopen_verify.json 报告")
    if stage_err:
        reasons.append("stage: " + stage_err)
    if reopen_err:
        reasons.append("reopen: " + reopen_err)

    json_error = bool(stage_err or reopen_err)
    mismatch = False
    for label, data in (("stage_verify", stage_data), ("reopen_verify", reopen_data)):
        if isinstance(data, dict) and data.get("song") and data["song"] != song:
            mismatch = True
            reasons.append("%s 内 song=%s 与报告名 song=%s 不一致" % (label, data["song"], song))

    assemble = stage_data.get("assemble") or {} if isinstance(stage_data, dict) else {}
    stage_entries = _dict_list(stage_data.get("stages")) if isinstance(stage_data, dict) else []
    sublevels = _dict_list(assemble.get("sublevels"))
    reopen_entries = _dict_list(reopen_data.get("stages")) if isinstance(reopen_data, dict) else []

    stage_passed = sum(1 for r in stage_entries if r.get("pass") is True)
    attached = sum(1 for r in sublevels if r.get("attached") is True)
    found = sum(1 for r in reopen_entries if r.get("found") is True)

    for label, entries, expected_n in (("stage_verify.stages", stage_entries, EXPECTED),
                                       ("assemble.sublevels", sublevels, EXPECTED),
                                       ("reopen.stages", reopen_entries, EXPECTED)):
        if len(entries) != expected_n:
            reasons.append("%s 条目数=%d，期望 %d" % (label, len(entries), expected_n))

    hard_error = False
    for r in stage_entries:
        if r.get("pass") is True:
            continue
        if r.get("error"):
            hard_error = True
            reason = "构建异常: %s" % r["error"]
        else:
            bits = []
            if not r.get("ue_exists"):
                bits.append("UE资产缺失")
            if not r.get("disk_exists"):
                bits.append("磁盘 .umap 缺失")
            elif int(r.get("bytes") or 0) <= 1000:
                bits.append("文件过小")
            if not r.get("stamped"):
                bits.append("阶段标记未写入")
            reason = " / ".join(bits) or "stage pass=false"
        failures.append({"level": "FAIL", "source": "stage_verify",
                         "stage": r.get("stage", "?"), "reason": reason})

    # 内容填充失败不推翻地图生成结果，但必须按阶段列出具体项并降级为 WARN。
    for r in stage_entries:
        content = r.get("content") or {}
        failed_items = content.get("failed") if isinstance(content, dict) else None
        if not isinstance(failed_items, list) or not failed_items:
            continue
        items = []
        for item in failed_items:
            if isinstance(item, dict):
                items.append(str(item.get("name") or item.get("item")
                                 or item.get("reason") or item))
            else:
                items.append(str(item))
        failures.append({"level": "WARN", "source": "content",
                         "stage": r.get("stage", "?"),
                         "reason": "内容填充失败 (%d 项): %s" % (len(items), " | ".join(items))})

    for r in sublevels:
        if r.get("attached") is True:
            continue
        reason = "总装未挂载子关卡"
        if r.get("error"):
            hard_error = True
            reason += ": %s" % r["error"]
        failures.append({"level": "FAIL", "source": "assemble",
                         "stage": r.get("stage", "?"), "reason": reason})

    for r in reopen_entries:
        if r.get("found") is True:
            continue
        failures.append({"level": "FAIL", "source": "reopen_verify",
                         "stage": r.get("stage", "?"),
                         "reason": "重开后阶段标记 Actor 丢失"})

    # 审计盲点：reopen.assemble.streaming_levels 里的 <error> 意味着子关卡挂载
    # 没有真正重开验证（UE API 属性名问题）。Manifest tags 是持久化证据，
    # 但 streaming 未验证必须降级为 WARN，不能静默 PASS。
    ra = reopen_data.get("assemble") or {} if isinstance(reopen_data, dict) else {}
    streaming = ra.get("streaming_levels")
    if isinstance(streaming, list) and any(
            "<error" in str(x) for x in streaming):
        failures.append({"level": "WARN", "source": "reopen_verify",
                         "stage": "assemble",
                         "reason": "子关卡持久化未验证（streaming_levels API 错误）：%s"
                                   % " | ".join(str(x)[:120] for x in streaming[:2])})

    complete = stage_passed == EXPECTED and attached == EXPECTED and found == EXPECTED
    zero = stage_passed == 0 or attached == 0 or found == 0
    fail_items = any(f["level"] == "FAIL" for f in failures)
    warn_items = any(f["level"] == "WARN" for f in failures)
    if missing_report or json_error or mismatch or hard_error or zero or fail_items:
        verdict = "FAIL"
    elif not complete or warn_items:
        verdict = "WARN"
    else:
        verdict = "PASS"

    return {
        "song": song,
        "verdict": verdict,
        "reports": {"stage_verify": paths.get("stage"), "reopen_verify": paths.get("reopen")},
        "checks": {
            "stages_generated": {"passed": stage_passed, "expected": EXPECTED,
                                 "ok": stage_passed == EXPECTED},
            "assemble_attached": {"attached": attached, "expected": EXPECTED,
                                  "ok": attached == EXPECTED},
            "reopen_found": {"found": found, "expected": EXPECTED,
                             "ok": found == EXPECTED},
        },
        "failures": failures,
        "reasons": reasons,
    }


def render_md(summary):
    lines = ["# MV 批次验证汇总", ""]
    lines.append("- 生成时间: %s" % summary["generated_at"])
    lines.append("- 日志目录: `%s`" % summary["log_dir"])
    lines.append("- 期望歌曲: %s" % (", ".join(summary["expected_songs"]) or "未指定（扫描全部报告）"))
    t = summary["totals"]
    lines.append("- 总计: %d 首 | PASS %d / WARN %d / FAIL %d" %
                 (t["songs"], t["PASS"], t["WARN"], t["FAIL"]))
    lines.append("")
    lines.append("| 歌曲 | 判定 | 阶段生成 | 总装挂载 | 重开标记 | FAIL项 | WARN项 |")
    lines.append("|---|---|---|---|---|---|---|")
    for s in summary["songs"]:
        c = s["checks"]
        lines.append("| %s | %s | %d/%d | %d/%d | %d/%d | %d | %d |" % (
            s["song"], s["verdict"],
            c["stages_generated"]["passed"], EXPECTED,
            c["assemble_attached"]["attached"], EXPECTED,
            c["reopen_found"]["found"], EXPECTED,
            sum(1 for f in s["failures"] if f.get("level") == "FAIL"),
            sum(1 for f in s["failures"] if f.get("level") == "WARN")))
    lines.append("")
    lines.append("判定规则: FAIL=缺报告/song 不一致/某项为 0/存在 error 或阶段级失败；"
                 "WARN=三项部分完成，或地图生成成功但 content.failed 非空；"
                 "PASS=三项均 12/12 且无失败项。优先级 FAIL > WARN > PASS。")
    lines.append("")
    for s in summary["songs"]:
        lines.append("## %s — %s" % (s["song"], s["verdict"]))
        lines.append("")
        if s["reasons"]:
            lines.append("说明: %s" % "；".join(s["reasons"]))
            lines.append("")
        if s["failures"]:
            for f in s["failures"]:
                lines.append("- [%s][%s] %s: %s" % (
                    f.get("level", "FAIL"), f["source"], f["stage"], f["reason"]))
        elif s["reasons"]:
            lines.append("- 无阶段级失败项（原因见上方说明）")
        else:
            lines.append("- 无失败阶段")
        lines.append("")
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description="汇总 MV 批量验证报告（纯 Python，不依赖 unreal）")
    parser.add_argument("--log-dir", default=default_log_dir(),
                        help="报告目录，默认 <工程根>/Saved/MV/Log")
    parser.add_argument("--expect-songs", default="",
                        help="逗号分隔的期望 song_id；缺失报告判 FAIL")
    args = parser.parse_args(argv)

    log_dir = os.path.abspath(args.log_dir)
    if not os.path.isdir(log_dir):
        print("[BatchCheck] 日志目录不存在: %s" % log_dir, file=sys.stderr)
        return 2

    expect = [x.strip() for x in args.expect_songs.split(",") if x.strip()]
    discovered = _discover(log_dir)
    song_ids = list(expect)
    for song in sorted(discovered):
        if song not in song_ids:
            song_ids.append(song)

    songs = [_evaluate(song, discovered.get(song, {"stage": None, "reopen": None}))
             for song in song_ids]
    totals = {"songs": len(songs)}
    for verdict in ("PASS", "WARN", "FAIL"):
        totals[verdict] = sum(1 for s in songs if s["verdict"] == verdict)

    summary = {
        "generated_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "log_dir": log_dir,
        "expected_songs": expect,
        "totals": totals,
        "songs": songs,
    }
    json_path = os.path.join(log_dir, JSON_OUT)
    md_path = os.path.join(log_dir, MD_OUT)
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(render_md(summary))

    for s in songs:
        c = s["checks"]
        n_fail = sum(1 for f in s["failures"] if f.get("level") == "FAIL")
        n_warn = sum(1 for f in s["failures"] if f.get("level") == "WARN")
        print("[BatchCheck] %-24s %-4s 阶段 %2d/%d 挂载 %2d/%d 重开 %2d/%d 问题 FAIL %d / WARN %d" % (
            s["song"], s["verdict"],
            c["stages_generated"]["passed"], EXPECTED,
            c["assemble_attached"]["attached"], EXPECTED,
            c["reopen_found"]["found"], EXPECTED,
            n_fail, n_warn))
    print("[BatchCheck] 总计 %d 首: PASS %d / WARN %d / FAIL %d" %
          (totals["songs"], totals["PASS"], totals["WARN"], totals["FAIL"]))
    print("[BatchCheck] JSON -> %s" % json_path)
    print("[BatchCheck] MD   -> %s" % md_path)
    return 1 if totals["FAIL"] else 0


if __name__ == "__main__":
    sys.exit(main())

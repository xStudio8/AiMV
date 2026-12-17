# -*- coding: utf-8 -*-
"""WuWa/ARP 无头管线编排层：一键跑全链 + 强验收 + 常驻负例自证。

不信任任何单脚本自报的 PASS：每一步都要求
  ① blender 进程退出码 0
  ② stdout 出现 "[GENERATOR] PASS"
  ③ 本次新写的 envelope 报告（mtime >= 本步起点）
  ④ mv_report 逐项重算通过（指纹/verdict/run_complete/counts/sources/新鲜度）
  ⑤ 声明的磁盘产物本次新写且非空
  ⑥ payload.out 与本步预期产物一致
最终落一份 WUWA_Pipeline_result.json envelope。

用法（BLENDER_EXE 必须指向 Blender 5.2，工程便携的 3.6/4.2 不支持 layered action）：
  set BLENDER_EXE=F:\\tool\\game\\Blender\\blender.EXE
  python Scripts/MV/pipelines/wuwa/wuwa_pipeline.py --selftest
  python Scripts/MV/pipelines/wuwa/wuwa_pipeline.py --run
  python Scripts/MV/pipelines/wuwa/wuwa_pipeline.py --verify
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wuwapipe as wp  # noqa: E402
mv_report = wp.ensure_syspath()   # mv_report.py 在上一级 Scripts/MV/

HERE = os.path.dirname(os.path.abspath(__file__))
RESULT = os.path.join(wp.OUT_DIR, "WUWA_Pipeline_result.json")

STAGES = (
    {"name": "WUWA_MESH", "script": "export_wuwa_mesh_fbx.py",
     "report": wp.REPORT_MESH, "out": wp.MESH_FBX,
     "artifacts": (wp.MESH_FBX,)},
    {"name": "ARP_FULL", "script": "bind_wuwa_arp_full.py",
     "report": wp.REPORT_BIND, "out": wp.BIND_BLEND,
     "artifacts": (wp.BIND_BLEND, wp.BIND_FBX)},
    {"name": "WEIGHT_XFER", "script": "transfer_mmd_weights.py",
     "report": wp.REPORT_TRANSFER, "out": wp.TRANSFER_BLEND,
     "artifacts": (wp.TRANSFER_BLEND,)},
    {"name": "ARP_VERIFY", "script": "verify_wuwa_arp_bind.py",
     "report": os.path.join(wp.OUT_DIR, "WuWa_arp_mmdsrc_fold_verify.json"),
     "out": wp.TRANSFER_BLEND, "argv": (wp.TRANSFER_BLEND,),
     "artifacts": ()},
    {"name": "ARP_DANCE", "script": "retarget_paragon_to_arp.py",
     "report": wp.REPORT_DANCE, "out": wp.DANCE_BLEND,
     "artifacts": (wp.DANCE_BLEND,)},
)


def blender_exe():
    exe = os.environ.get("BLENDER_EXE") or shutil.which("blender")
    if not exe or not os.path.isfile(exe):
        raise RuntimeError("找不到 Blender：请设置 BLENDER_EXE（需 5.2+，"
                           "工程便携的 3.6/4.2 不支持 layered action）")
    return exe


def check_stage(st, run_start):
    """单步强验收：报告 / 产物 / 时序，返回 problems 列表。"""
    problems = []
    problems += mv_report.verify_report(
        st["report"], run_start=run_start, require_checks=True,
        expected_out=st["out"])
    for path in st["artifacts"]:
        if not os.path.isfile(path) or os.path.getsize(path) == 0:
            problems.append("产物缺失或为空: %s" % path)
        elif os.path.getmtime(path) < run_start - 2:
            problems.append("产物不是本次新写: %s" % path)
    return problems


def run():
    exe = blender_exe()
    started = time.time()
    stages = []
    for st in STAGES:
        stage_start = time.time()
        cmd = [exe, "-b", "--python-exit-code", "1", "--python",
               os.path.join(HERE, st["script"])]
        if st.get("argv"):
            cmd += ["--"] + list(st["argv"])
        proc = subprocess.run(cmd, capture_output=True, text=True,
                              encoding="utf-8", errors="replace")
        out = (proc.stdout or "") + (proc.stderr or "")
        verdict = "[%s] PASS" % st["name"]
        problems = []
        if proc.returncode != 0:
            problems.append("退出码 %d" % proc.returncode)
        if verdict not in out:
            problems.append("stdout 缺 %s" % verdict)
        problems += check_stage(st, stage_start)
        stages.append({"name": st["name"], "script": st["script"],
                       "exit_code": proc.returncode,
                       "stdout_verdict": verdict in out,
                       "problems": problems,
                       "elapsed": round(time.time() - stage_start, 1)})
        print("[PIPELINE] %-12s %s %s" %
              (st["name"], "PASS" if not problems else "FAIL",
               "; ".join(problems[:2])))
        if problems:
            payload = {"stages": stages, "out": wp.DANCE_BLEND,
                       "failed_stage": st["name"]}
            mv_report.write_report(RESULT, payload, generator="WUWA_PIPELINE",
                                   verdict="FAIL",
                                   counts={"PASS": len(stages) - 1, "FAIL": 1},
                                   run_complete=False, full_coverage=False,
                                   sources=[s["report"] for s in STAGES[:len(stages)]])
            return 1
    payload = {"stages": stages, "out": wp.DANCE_BLEND,
               "blender": exe, "chain": [s["name"] for s in STAGES]}
    mv_report.write_report(
        RESULT, payload, generator="WUWA_PIPELINE",
        verdict="PASS",
        counts={"PASS": len(stages), "FAIL": 0},
        sources=[s["report"] for s in STAGES])
    print("[PIPELINE] PASS %d/%d stages, result=%s（%.1fs）"
          % (len(stages), len(stages), RESULT, time.time() - started))
    return 0


def verify():
    """只读校验既有链路报告（不重跑）；用于交付前复核。"""
    problems = []
    for st in STAGES:
        p = mv_report.verify_report(st["report"], require_checks=True,
                                    expected_out=st["out"])
        problems += ["%s: %s" % (st["name"], x) for x in p]
        print("[PIPELINE] verify %-12s %s" %
              (st["name"], "PASS" if not p else "FAIL " + "; ".join(p[:2])))
    if os.path.isfile(RESULT):
        p = mv_report.verify_report(RESULT)
        problems += ["WUWA_Pipeline_result: %s" % x for x in p]
    print("[PIPELINE] %s total_problems=%d" %
          ("PASS" if not problems else "FAIL", len(problems)))
    return 0 if not problems else 1


def selftest():
    """常驻负例自证：伪造报告必须被逐项重算 / 新鲜度 / 指纹门禁拒绝。"""
    tmp = tempfile.mkdtemp(prefix="wuwapipe_selftest_")
    good = os.path.join(tmp, "good.json")
    mv_report.write_report(good, {"ok": True, "out": "x.blend",
                                  "checks": {"a": "PASS", "b": "PASS"}},
                           generator="TEST", verdict="PASS",
                           counts={"PASS": 2, "FAIL": 0, "WARN": 0, "INFO": 0},
                           sources=[])
    cases = []
    with open(good, encoding="utf-8") as f:
        base = json.load(f)

    def write(name, mutator, raw=None):
        p = os.path.join(tmp, name + ".json")
        if raw is not None:
            with open(p, "w", encoding="utf-8") as f:
                f.write(raw)
        else:
            d = json.loads(json.dumps(base))
            mutator(d)
            with open(p, "w", encoding="utf-8") as f:
                json.dump(d, f, ensure_ascii=False)
        return p

    cases.append(("legacy_report", write("legacy", lambda d: None,
                                         raw='{"ok": true, "verdict": "PASS"}')))
    cases.append(("half_written_json", write("half", lambda d: None,
                                             raw='{"schema": ')))
    cases.append(("tampered_payload", write(
        "tamper", lambda d: d["payload"].update({"ok": False}))))
    cases.append(("fail_verdict", write(
        "failv", lambda d: d.update({"verdict": "FAIL"}))))
    cases.append(("unknown_verdict", write(
        "unkv", lambda d: d.update({"verdict": "UNKNOWN"}))))
    cases.append(("incomplete_run", write(
        "incomplete", lambda d: d.update({"run_complete": False}))))
    cases.append(("partial_coverage", write(
        "partial", lambda d: d.update({"full_coverage": False}))))
    cases.append(("counts_lie", write(
        "counts", lambda d: d["counts"].update({"PASS": 99}))))
    cases.append(("future_epoch", write(
        "future", lambda d: d.update({"generated_epoch": time.time() + 99999}))))
    cases.append(("stale_epoch", write(
        "stale", lambda d: d.update({"generated_epoch": 1.0,
                                     "generated": "1970-01-01 00:00:00"}))))
    cases.append(("missing_source", write(
        "src", lambda d: d.update({"sources": [os.path.join(tmp, "nope.bin")]}))))
    cases.append(("expected_out_mismatch", None))

    results = []
    for name, path in cases[:-1]:
        probs = mv_report.verify_report(path, run_start=time.time() + 100)
        # run_start 放未来会额外触发「不是本次新写」，对所有样例都成立；
        # 去掉时间因素再单独验一次，确保是内容本身被拒
        probs_content = mv_report.verify_report(path)
        results.append({"case": name,
                        "rejected_by_content": bool(probs_content),
                        "rejected_by_freshness": bool(probs)})
    # expected_out 不一致
    p = mv_report.verify_report(good, expected_out="other.blend")
    results.append({"case": "expected_out_mismatch",
                    "rejected_by_content": bool(p), "rejected_by_freshness": bool(p)})
    # 合法报告必须真的通过（否则门禁恒 FAIL，也是失效）
    ok_problems = mv_report.verify_report(good)
    passed = all(r["rejected_by_content"] for r in results) and not ok_problems
    print("[PIPELINE_SELFTEST] %s cases=%d positive_clean=%s" %
          ("PASS" if passed else "FAIL", len(results), not ok_problems))
    for r in results:
        if not r["rejected_by_content"]:
            print("[PIPELINE_SELFTEST] NOT REJECTED: %s" % r["case"])
    shutil.rmtree(tmp, ignore_errors=True)
    return 0 if passed else 1


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=False)
    g.add_argument("--run", action="store_true")
    g.add_argument("--verify", action="store_true")
    g.add_argument("--selftest", action="store_true")
    ap.add_argument("--routes", action="store_true", help="打印脚本路线状态索引")
    a = ap.parse_args()
    if a.routes:
        for name, r in sorted(wp.ROUTES.items(), key=lambda kv: (kv[1][1], kv[0])):
            print("[%-11s] stage=%s %-28s -> %s" % (r[0], r[1], name, r[3]))
        return 0
    if not (a.run or a.verify or a.selftest):
        ap.error("需要 --run / --verify / --selftest 之一")
    if a.selftest:
        return selftest()
    if a.verify:
        return verify()
    return run()


if __name__ == "__main__":
    sys.exit(main())

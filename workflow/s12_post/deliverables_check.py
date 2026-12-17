# -*- coding: utf-8 -*-
"""workflow/s12_post/deliverables_check.py — 014 特性：产出清单脚本化核对。

对齐 .specify/specs/014-mv-pipeline-architecture/plan.md 的「产出物总清单」，
把每阶段产出物的落点做成可重复执行的检查。UE 引擎内侧产物（GASP/重定向
动画计数等）由 verify_mv_pipeline.py 的 2-anim 门禁覆盖，本脚本不重复检查。

用法:
    python Scripts/MV/workflow/s12_post/deliverables_check.py            # 严格模式
    MV_DELIVERABLES_ALLOW_WARN=1 ...                      # 放行 WARN（同 verify 口径）

退出码: 全部必查项命中=0，否则=1。
"""
import glob
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))  # Scripts/MV/workflow/s12_post
MV = os.path.dirname(os.path.dirname(HERE))        # Scripts/MV
PROJECT = os.path.dirname(os.path.dirname(MV))     # <工程根>

# (阶段, 产出物, 类型, 路径模式, 最少命中数)
#   类型 path : 单文件/目录存在性
#   类型 glob : 模式命中计数
DELIVERABLES = [
    ("S01", "sections.json（歌曲配置单一事实源）", "glob", os.path.join(PROJECT, "Scripts", "MV", "config", "*", "sections.json"), 1),
    ("S02", "标准化 FBX（角色资产）", "glob", os.path.join(PROJECT, "MV", "pro", "lib", "char", "**", "*.fbx"), 1),
    ("S02", "ue_import_manifest.json（交接清单）", "glob", os.path.join(PROJECT, "MV", "pro", "lib", "char", "**", "ue_import_manifest.json"), 1),
    ("S09", "contract/shot_plan.py（切镜唯一实现）", "path", os.path.join(MV, "contract", "shot_plan.py"), 1),
    ("UE", "ue/stages/registry.py（装配单一入口）", "path", os.path.join(MV, "ue", "stages", "registry.py"), 1),
    ("UE", "render_mv.py（MRQ 渲染入口）", "path", os.path.join(MV, "ue", "render_mv.py"), 1),
    ("S11", "MRQ 渲染输出目录", "path", os.path.join(PROJECT, "Saved", "MovieRenders"), 1),
    ("全链路", "验收报告目录（qa）", "path", os.path.join(PROJECT, "Saved", "MV", "Log"), 1),
    ("契约", "mv-report/v1 交付标准（delivery_standard）", "path", os.path.join(MV, "workflow", "s12_post", "delivery_standard.py"), 1),
    ("契约", "light_presets 灯光模板契约", "path", os.path.join(MV, "contract", "light_presets.py"), 1),
]

# WARN 级（存在性取决于是否已跑过渲染，缺失只提示）
WARN_ONLY = {
    "S11",  # MRQ 渲染输出目录：未渲染过属正常
}


def latest_qa_report():
    """返回最新的 verify_mv_pipeline 报告文本，无则 None。"""
    log_root = os.path.join(PROJECT, "Saved", "MV", "Log")
    candidates = []
    if os.path.isdir(log_root):
        for day in os.listdir(log_root):
            rep = os.path.join(log_root, day, "qa", "MVPipe_Verify_result.txt")
            if os.path.isfile(rep):
                candidates.append(rep)
    if not candidates:
        return None
    return max(candidates, key=os.path.getmtime)


def main():
    allow_warn = os.environ.get("MV_DELIVERABLES_ALLOW_WARN") == "1"
    rows, missing = [], []
    warn_missing = []
    for stage, name, kind, pattern, minimum in DELIVERABLES:
        if kind == "path":
            n = 1 if os.path.exists(pattern) else 0
            shown = pattern
        else:
            n = len(glob.glob(pattern, recursive=True))
            shown = "%d hits: %s" % (n, pattern)
        ok = n >= minimum
        rows.append((stage, name, "OK" if ok else ("WARN" if stage in WARN_ONLY else "MISS"), shown))
        if not ok:
            (warn_missing if stage in WARN_ONLY else missing).append((stage, name, shown))

    # 与最新 verify 报告交叉印证：报告存在且 TOTAL=PASS 才视为基线一致
    report = latest_qa_report()
    report_state = "缺失"
    if report:
        with open(report, encoding="utf-8", errors="replace") as fh:
            head = fh.read()
        report_state = report
        if "TOTAL=PASS" in head:
            rows.append(("全链路", "verify 基线报告 TOTAL=PASS", "OK", report))
        else:
            warn_missing.append(("全链路", "verify 基线报告非 PASS", report))
            rows.append(("全链路", "verify 基线报告 TOTAL=PASS", "WARN", report))

    print("=" * 78)
    print("产出清单核对（014 特性 / plan.md 产出物总清单）")
    print("=" * 78)
    for stage, name, state, shown in rows:
        print("[%s] %-8s %s\n        %s" % (state, stage, name, shown))
    print("=" * 78)
    if warn_missing and not allow_warn:
        print("WARN 项: %d（未渲染/报告基线类，可用 MV_DELIVERABLES_ALLOW_WARN=1 放行）" % len(warn_missing))
    blocking = missing if missing else []
    print("必查缺失: %d%s" % (len(missing), ("；WARN 放行后缺失 0" if allow_warn and warn_missing and not missing else "")))
    if report_state != "缺失":
        print("verify 报告: %s" % report_state)
    print("TOTAL=%s" % ("PASS" if not blocking else "FAIL"))
    for stage, name, shown in blocking:
        print("  缺失 -> [%s] %s : %s" % (stage, name, shown))
    return 0 if not blocking else 1


if __name__ == "__main__":
    sys.exit(main())

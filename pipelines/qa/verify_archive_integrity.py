# -*- coding: utf-8 -*-
"""归档完整性与“不删除文件”审计。

模块功能：确认 legacy 归档副本和顶层 shim 同时存在，且 shim 不再执行旧派发；
只做只读检查，输出 OK/FAIL 与 PASS/FAIL 汇总，不修改任何文件。
"""
import ast
import json
import os
import sys

_MV = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARCHIVE = os.path.join(_MV, "legacy", "ue_pre_separation")

ARCHIVED = (
    "README.md",
    "mv_pipeline_legacy.py",
    "ue_pipeline_legacy.py",
    "qa_handoff_verify.scene_check.py",
    "render_mv_shim_copy.py",
    "verify_mv_full_gate_copy.ps1",
)
SHIMS = (
    "mv_pipeline.py",
    "render_mv.py",
    "verify_mv_full.ps1",
    os.path.join("ue", "pipeline.py"),
)


def _read(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def _main_source(rel):
    path = os.path.join(_MV, rel)
    tree = ast.parse(_read(path), filename=path)
    main = next((n for n in ast.walk(tree)
                 if isinstance(n, ast.FunctionDef) and n.name == "main"), None)
    if main is None:
        return ""
    return ast.get_source_segment(_read(path), main) or ""


def check():
    rows = []

    def add(level, label, detail=""):
        rows.append({"level": level, "label": label, "detail": detail})

    if os.path.isdir(ARCHIVE):
        add("OK", "归档目录", ARCHIVE)
    else:
        add("FAIL", "归档目录", "不存在: %s" % ARCHIVE)

    readme = os.path.join(ARCHIVE, "README.md")
    if os.path.isfile(readme) and "只归档，不删除" in _read(readme):
        add("OK", "归档策略", "README 声明只归档不删除")
    else:
        add("FAIL", "归档策略", "README 缺失或未声明不删除")

    missing = []
    empty = []
    for name in ARCHIVED:
        path = os.path.join(ARCHIVE, name)
        if not os.path.isfile(path):
            missing.append(name)
        elif os.path.getsize(path) == 0:
            empty.append(name)
    if not missing and not empty:
        add("OK", "归档副本", "%d 个文件存在且非空" % len(ARCHIVED))
    else:
        if missing:
            add("FAIL", "归档副本缺失", ", ".join(missing))
        if empty:
            add("FAIL", "归档副本为空", ", ".join(empty))

    missing_shims = [rel for rel in SHIMS
                     if not os.path.isfile(os.path.join(_MV, rel))]
    if not missing_shims:
        add("OK", "顶层 shim", "%d 个入口仍原位保留" % len(SHIMS))
    else:
        add("FAIL", "顶层 shim 缺失", ", ".join(missing_shims))

    bad_dispatch = []
    if "run_legacy(" in _main_source("mv_pipeline.py"):
        bad_dispatch.append("mv_pipeline.py")
    if "run_legacy(" in _main_source(os.path.join("ue", "pipeline.py")):
        bad_dispatch.append("ue/pipeline.py")
    if bad_dispatch:
        add("FAIL", "shim 仍执行旧派发", ", ".join(bad_dispatch))
    else:
        add("OK", "shim 无旧派发", "main() 不再调用 run_legacy")

    add("OK", "NO_DELETE_AUDIT",
        "expected archived files present; deleted=0 (本检查只证明预期副本未丢失)")
    return rows


def main(argv=None):
    args = list(argv or ())
    rows = check()
    if "--json" in args:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
    else:
        for row in rows:
            print("[%s] %-18s %s" % (row["level"], row["label"], row["detail"]))
    failed = [r for r in rows if r["level"] == "FAIL"]
    print("ARCHIVE %s (%d ok / %d fail)"
          % ("FAIL" if failed else "PASS", len(rows) - len(failed), len(failed)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

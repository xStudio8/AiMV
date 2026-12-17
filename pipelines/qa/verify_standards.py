# -*- coding: utf-8 -*-
"""官方标准配置校验：逐项比对 contract/standards/*.json 与源码字面量，落 mv-report/v1。

模块功能：读取标准 JSON 配置并检查 Blender/UE/Rig/阶段源码是否符合官方标准；
不 import unreal / bpy，可在系统 Python 下直接运行。
"""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
MV = os.path.dirname(HERE)
if MV not in sys.path:
    sys.path.insert(0, MV)

from contract.standards import NAMES, check_all  # noqa: E402
from ue.report import write_report  # noqa: E402

import mv_log  # noqa: E402

LOGDIR = mv_log.log_dir()


def main():
    results, problems = check_all(MV)
    bad = [r for r in results if not r["ok"]]
    ok = not bad and not problems
    L = ["[STDVERIFY] checks=%d fail=%d config_problems=%d" %
         (len(results), len(bad), len(problems))]
    for r in results:
        L.append("[%s] %-34s %-24s %s" %
                 ("OK  " if r["ok"] else "FAIL", r["id"], r["label"], r["detail"]))
    for msg in problems:
        L.append("[FAIL] config %s" % msg)
    L.append("VERDICT=%s" % ("PASS" if ok else "FAIL"))

    os.makedirs(LOGDIR, exist_ok=True)
    out = os.path.join(LOGDIR, "standards_verify_%s.json" % time.strftime("%H%M%S"))
    write_report(out, {"results": results, "config_problems": problems},
                 generator="verify_standards",
                 verdict="PASS" if ok else "FAIL",
                 counts={"checks": len(results), "fail": len(bad),
                         "config_problems": len(problems)},
                 sources=list(NAMES))
    print("\n".join(L))
    print("REPORT=" + out)
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()

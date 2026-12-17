# -*- coding: utf-8 -*-
r"""PBR 检查驱动：subprocess 调 UE 命令行执行 ue_pbr_check.py（限时）。"""
import os
import subprocess
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_MV = os.path.abspath(os.path.join(_HERE, "..", "..", ".."))
if _MV not in sys.path:
    sys.path.insert(0, _MV)

from contract.paths import PROJECT, SAVED_MV, UE_CMD, UPROJECT  # noqa: E402

UE = os.environ.get("MV_UE_CMD") or UE_CMD
PROJECT_FILE = os.environ.get("MV_UPROJECT") or UPROJECT
SCRIPT = os.environ.get("MV_PBR_SCRIPT") or os.path.join(
    PROJECT, "Scripts", "MV", "workflow", "s02_model", "ue_material", "ue_pbr_check.py")
LOG = os.environ.get("MV_PBR_LOG") or os.path.join(
    SAVED_MV, "Log", "pbr_check2.log")


def main():
    log_dir = os.path.dirname(LOG)
    if log_dir:
        os.makedirs(log_dir, exist_ok=True)
    try:
        r = subprocess.run([UE, PROJECT_FILE, "-run=pythonscript", "-script=" + SCRIPT],
                           capture_output=True, text=True, timeout=280)
        out = (r.stdout or "") + (r.stderr or "")
        exit_code = r.returncode
    except subprocess.TimeoutExpired as e:
        # UE 命令行 pythonscript 已三次实证卡顿/超时——捕获写日志
        out = str(e)
        exit_code = -1
    with open(LOG, "w", encoding="utf-8") as f:
        f.write(out)
    print("EXIT=", exit_code)
    for line in out.splitlines():
        if "[PBC]" in line or "LogPython" in line:
            print(line[:120], flush=True)


if __name__ == "__main__":
    main()

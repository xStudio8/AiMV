# -*- coding: utf-8 -*-
"""短剧工作流唯一 Python 入口（registry / steps / doctor 视图）。

registry: 三视图一致性机判（无 Blender 依赖）
steps:    check/fix 调度（blender -b 子进程）
doctor:   转发到 Blender 侧体检（未配 blender 时显式失败）
"""
import argparse
import json
import os
import sys

_ROOT = os.path.dirname(os.path.abspath(__file__))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from registry import RegistryError, registry_payload, validate_registry  # noqa: E402


def _cmd_registry(args):
    root = os.path.abspath(args.root) if args.root else _ROOT
    try:
        validate_registry(root, strict=args.strict)
    except RegistryError as exc:
        print("REGISTRY_ERROR=%s" % exc)
        print("VERDICT=FAIL")
        return 1
    print(json.dumps(registry_payload(), ensure_ascii=False, indent=2))
    print("VERDICT=PASS")
    return 0


def _cmd_steps(args):
    import runner
    payload, code = runner.execute_steps(args.steps, args.mode)
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return code


def _cmd_doctor(args):
    import runner
    blender = runner.find_blender()
    if not blender:
        print("VERDICT=FAIL 未找到 blender.exe（可设 MV_BLENDER）")
        return 1
    script = os.path.join(_ROOT, "doctor_check.py")
    if not os.path.isfile(script):
        print("VERDICT=FAIL 未找到 doctor_check.py")
        return 1
    proc_args = [blender, "--factory-startup", "-b", "-noaudio",
                 "--python", script, "--"]
    if args.strict:
        proc_args.append("--strict")
    import subprocess
    try:
        proc = subprocess.run(proc_args, capture_output=True, text=True,
                              errors="replace")
    except OSError as exc:
        print("VERDICT=FAIL blender 启动失败: %s" % exc)
        return 1
    if proc.stdout:
        print(proc.stdout)
    if proc.stderr:
        print(proc.stderr, file=sys.stderr)
    if "VERDICT=FAIL" in (proc.stdout or ""):
        return 1
    return proc.returncode


def main(argv=None):
    ap = argparse.ArgumentParser(prog="drama.cli")
    sub = ap.add_subparsers(dest="cmd", required=True)
    reg = sub.add_parser("registry")
    reg.add_argument("--root", default="")
    reg.add_argument("--strict", action="store_true")
    steps = sub.add_parser("steps")
    steps.add_argument("-Mode", "--mode", default="check",
                       choices=("check", "fix"))
    steps.add_argument("-Steps", "--steps", default="all")
    doc = sub.add_parser("doctor")
    doc.add_argument("--strict", action="store_true")
    args = ap.parse_args(argv)
    if args.cmd == "registry":
        return _cmd_registry(args)
    if args.cmd == "steps":
        return _cmd_steps(args)
    return _cmd_doctor(args)


if __name__ == "__main__":
    sys.exit(main())

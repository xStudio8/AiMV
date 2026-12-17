# -*- coding: utf-8 -*-
"""短剧 check/fix 调度（移植自开源影视流程 stages/runner.py）。

只读 registry，不复制步骤映射；逐个 blender -b 子进程执行 <name>_<mode>.py，
解析输出中的 VERDICT= 行判定，不因单步失败中断后续步骤。
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import time

import common
from registry import CHECKPOINT_STEPS, CHECKPOINT_STAGE_DIRS

_STEP_BY_NAME = {name: num for num, name, _stage, _label in CHECKPOINT_STEPS}
_ALL_IDS = [num for num, _name, _stage, _label in CHECKPOINT_STEPS]

_DEFAULT_MASTER = "Assets/mv/pro/drama_master.blend"


def resolve_steps(spec="all"):
    """接受 all / 1,4 / 01,04 / spec,voice / 01_spec。"""
    if spec is None or str(spec).strip().lower() in ("", "all"):
        return list(_ALL_IDS)
    result = []
    for token in str(spec).split(","):
        value = token.strip()
        if not value:
            continue
        num = None
        if value.isdigit():
            num = value.zfill(2)
        else:
            value_lower = value.lower()
            num = _STEP_BY_NAME.get(value_lower)
            if num is None and "_" in value_lower:
                num = value_lower.split("_", 1)[0].zfill(2)
            if num is None:
                num = next(
                    (n for n, name, _s, _l in CHECKPOINT_STEPS if name in value_lower),
                    None,
                )
        if num not in _ALL_IDS:
            raise ValueError("未知步骤: %s" % token)
        if num not in result:
            result.append(num)
    return result


def step_paths(step, mode, root=None, file=None):
    """返回 (目标.blend, <name>_<mode>.py)。

    目标默认 master（Assets/mv/pro/drama_master.blend），旧检查点存在则向后
    兼容；file 显式覆盖（负例验证临时副本用）。
    """
    root = root or common.DRAMA_DIR
    numbers = resolve_steps(step)
    if len(numbers) != 1:
        raise ValueError("step_paths 需要单个步骤: %s" % step)
    num = numbers[0]
    name = next(step_name for step_num, step_name, _s, _l in CHECKPOINT_STEPS
                if step_num == num)
    stage = CHECKPOINT_STAGE_DIRS[num]
    script = os.path.join(root, stage, "%s_%s.py" % (name, mode))
    if file:
        blend = file
    else:
        legacy = os.path.join(root, stage, "%s_%s.blend" % (num, name))
        if os.path.isfile(legacy):
            blend = legacy
        else:
            proj = common.repo_root()
            blend = os.path.join(proj, _DEFAULT_MASTER) if proj else ""
    return blend, script


def find_blender(explicit=None):
    """解析 blender.exe：显式参数 > MV_BLENDER > PATH > 常见安装路径。"""
    import shutil
    if explicit:
        return explicit
    env = os.environ.get("MV_BLENDER")
    if env and os.path.isfile(env):
        return env
    found = shutil.which("blender") or shutil.which("blender.exe")
    if found:
        return found
    # 契约默认 + 常见安装路径
    try:
        _mv_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        if _mv_root not in sys.path:
            sys.path.insert(0, _mv_root)
        from contract.paths import BLENDER_CMD
        _candidates = (os.path.dirname(BLENDER_CMD),
                       "C:/Program Files/Blender Foundation")
    except Exception:
        _candidates = ("C:/Program Files/Blender Foundation",)
    for base in _candidates:
        direct = os.path.join(base, "blender.exe")
        if os.path.isfile(direct):
            return direct
        if os.path.isdir(base):
            for name in sorted(os.listdir(base)):
                exe = os.path.join(base, name, "blender.exe")
                if os.path.isfile(exe):
                    return exe
    return None


def build_blender_args(blend, script, file=None):
    """构造 Blender 参数（不含 blender 可执行文件路径）。"""
    args = ["-b", blend, "-noaudio", "--python", script]
    if file:
        args.extend(["--", "--file", file])
    return args


def execute_steps(steps="all", mode="check", root=None, blender=None,
                  file=None, log_dir_path=None):
    """逐个执行 check/fix；返回 (payload, 退出码)，不抛异常中断后续步骤。"""
    root = root or common.DRAMA_DIR
    blender = blender or find_blender()
    log_dir_path = log_dir_path or common.saved_mv_log_dir(
        time.strftime("%Y%m%d"))
    results = []
    for num in resolve_steps(steps):
        blend, script = step_paths(num, mode, root=root, file=file)
        if not blend or not os.path.isfile(blend):
            results.append({"step": num, "verdict": "FAIL",
                            "reason": "缺检查点文件: %s" % blend})
            continue
        if not os.path.isfile(script):
            results.append({"step": num, "verdict": "FAIL",
                            "reason": "缺脚本: %s" % script})
            continue
        if not blender:
            results.append({"step": num, "verdict": "FAIL", "reason": "未找到 blender"})
            continue
        try:
            proc = subprocess.run(
                [blender] + build_blender_args(blend, script, file=file),
                capture_output=True, text=True, errors="replace",
            )
        except OSError as exc:
            results.append({"step": num, "verdict": "FAIL",
                            "reason": "blender 启动失败: %s" % exc})
            continue
        text = (proc.stdout or "") + (proc.stderr or "")
        match = re.search(r"VERDICT=(\w+)", text)
        verdict = match.group(1) if match else ""
        log_path = os.path.join(log_dir_path, "drama_steps_%s_%s.log" % (num, mode))
        with open(log_path, "w", encoding="utf-8", errors="replace") as fh:
            fh.write(text)
        ok = proc.returncode == 0 and verdict == "PASS"
        results.append({
            "step": num,
            "verdict": "PASS" if ok else "FAIL",
            "exit": proc.returncode,
            "reported_verdict": verdict,
            "log": log_path,
        })
    failed = [r for r in results if r["verdict"] == "FAIL"]
    payload = {"mode": mode, "results": results, "failed": len(failed)}
    return payload, 1 if failed else 0

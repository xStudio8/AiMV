# -*- coding: utf-8 -*-
"""渲染兼容 shim：外部 commandlet 重试、低内存启动守卫与 Saved 证据落盘。

模块功能：UE 内仍转发到 ue.render_mv.render_mv；外部命令行用本文件带
3 次重试、低内存启动器检查，并把每次 stdout/stderr 写入 Saved/MV/Log。
"""
import os
import subprocess
import sys

_MV = os.path.dirname(os.path.abspath(__file__))
_PROJECT = os.path.dirname(os.path.dirname(_MV))
if _MV not in sys.path:
    sys.path.insert(0, _MV)

MAX_ATTEMPTS = 3
LAUNCH_BAT = os.path.join(_PROJECT, "Tools", "MV_Setup", "launch_editor.bat")
UE_SCRIPT = os.path.join(_MV, "ue", "render_mv.py")
UPROJECT = os.path.join(_PROJECT, "VirtualStudio.uproject")
EVIDENCE_DIR = os.path.join(_PROJECT, "Saved", "MV", "Log", "render")


def launch_guard():
    """低内存编辑器启动器必须存在；否则拒绝 commandlet 渲染。"""
    if not os.path.isfile(LAUNCH_BAT):
        raise SystemExit("低内存启动器不存在，禁止启动渲染 commandlet: %s" % LAUNCH_BAT)
    return LAUNCH_BAT


def build_commandlet_command(argv=None):
    """MRQ 必须走完整编辑器会话；commandlet 没有 PIE world，不能提交渲染。"""
    args = [a for a in (argv or ()) if not a.startswith("--retry")]
    engine = os.environ.get("UE_ENGINE") or "UnrealEditor-Cmd.exe"
    script_and_args = " ".join([UE_SCRIPT] + args)
    return [
        engine, UPROJECT,
        '-ExecutePythonScript="%s"' % script_and_args,
        "-unattended", "-nopause", "-nosplash",
    ]


def render_env(argv=None):
    """commandlet 不转发自定义 argv，脚本参数同时写入环境变量兜底。"""
    args = list(argv or ())
    env = os.environ.copy()
    if "--song-id" in args:
        i = args.index("--song-id")
        if i + 1 < len(args):
            env["MV_SONG_ID"] = args[i + 1]
    for flag, key in (("--mode", "MV_MODE"), ("--frames", "MV_FRAMES"),
                      ("--batch-size", "MV_BATCH_SIZE")):
        if flag in args:
            i = args.index(flag)
            if i + 1 < len(args):
                env[key] = args[i + 1]
    return env


def run_with_retry(cmd, attempts=MAX_ATTEMPTS, evidence_dir=EVIDENCE_DIR, env=None):
    """最多 3 次；每次 stdout/stderr 落 Saved/*.txt，失败不靠 stdout 猜结果。"""
    os.makedirs(evidence_dir, exist_ok=True)
    for attempt in range(1, max(1, int(attempts)) + 1):
        proc = subprocess.run(cmd, capture_output=True, text=True, env=env)
        evidence = os.path.join(evidence_dir, "render_attempt_%d.txt" % attempt)
        with open(evidence, "w", encoding="utf-8") as f:
            f.write("command=%s\nreturncode=%s\n\n[stdout]\n%s\n\n[stderr]\n%s\n"
                    % (" ".join(cmd), proc.returncode, proc.stdout, proc.stderr))
        print("[RenderMV] attempt %d/%d -> %s (evidence %s)"
              % (attempt, attempts, proc.returncode, evidence))
        if proc.returncode == 0:
            return 0
    return 1


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if "--ue-script" in args:
        from ue.render_mv import render_mv
        return 0 if render_mv([a for a in args if a != "--ue-script"]) else 1
    launch_guard()
    env = render_env(args)
    # 先写入环境，UE 侧 render_config 在 import 时就要解析正确的歌曲。
    os.environ.update({k: env[k] for k in ("MV_SONG_ID", "MV_MODE", "MV_FRAMES", "MV_BATCH_SIZE")
                       if k in env})
    return run_with_retry(build_commandlet_command(args), env=env)


if __name__ == "__main__":
    raise SystemExit(main())

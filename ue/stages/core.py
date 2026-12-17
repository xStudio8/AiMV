# -*- coding: utf-8 -*-
"""UE 阶段步骤框架: 每步一个脚本, 提供 correct/fix/validate/inspect 四个动作。

模块功能：提供阶段步骤的注册、参数解析与四动作分发内核，并把 verdict 落 mv-report。
设计 (依据 Docs/3D音乐MV项目结构设计.md 阶段 C/D):
  C1 fbx_import   UE 导入标准化 FBX (模型/骨架/网格/材质/贴图)
  C2 rig_anim     骨架与动画一致性 (骨架匹配/根位移是否生效)
  C3 morph        捏脸 Morph Target 落地情况
  C4 outfit       服装动态换装槽位 (Leader/Follower)
  D1 stage_scene  舞台场景: 相机/灯光/角色 Actor
  D2 master_seq   Master_Seq 装配: 音频/段落/角色动画轨
  D3 camera_aim   相机对位 (瞄准点与角色实际位置偏差)
  D4 render_gate  渲染前置门禁 (出片前自检)

调用:
  UnrealEditor-Cmd.exe <proj> -run=pythonscript -script=Scripts/MV/workflow/_runner/run_stage.py ^
    -- --list
    -- --step C2 --action validate
每个动作写报告到 Saved/MV/Log/<日期>/<阶段>/ue_stage_<step>_<action>.txt
"""
import json
import os
import sys
import time

import unreal

_HERE = os.path.dirname(os.path.abspath(__file__))
_SETUP = os.path.dirname(os.path.dirname(_HERE))
_ROOT = os.path.dirname(os.path.dirname(_SETUP))
if _SETUP not in sys.path:
    sys.path.insert(0, _SETUP)
from ue.log import report_path  # noqa: E402
from ue.report import write_report, VERDICT_PASS, VERDICT_FAIL  # noqa: E402

STEPS = {}
ORDER = []
DEFAULT_SCENE = "chuying"   # 本框架 D 阶段验收对象是《最初的声音》独立舞台


def step(sid, name, desc, scene: str | None = DEFAULT_SCENE):
    """注册一个步骤: scene = 该步骤独占的关卡角色; None = 不加载关卡的序列/资产步骤。"""
    def deco(fn):
        def entry(ctx, action):
            holder = fn(ctx)
            if isinstance(holder, dict):
                f = holder.get(action)
            else:
                f = getattr(holder, action, None)
            if f is None:
                return VERDICT_FAIL, {
                    "error": "步骤 %s 不支持动作 %s" % (sid, action)}
            t0 = time.time()
            try:
                verdict, payload = f(ctx)
            except Exception as e:
                import traceback
                verdict = VERDICT_FAIL
                payload = {"error": repr(e),
                           "traceback": traceback.format_exc()[-2000:]}
            payload = dict(payload or {})
            payload["elapsed_sec"] = round(time.time() - t0, 2)
            return verdict, payload
        entry.step_id = sid
        entry.step_name = name
        entry.step_desc = desc
        entry.scene_role = scene
        STEPS[sid] = entry
        ORDER.append(sid)
        return fn
    return deco


def run_action(step_entry, action, ctx):
    return step_entry(ctx, action)


def _ctx(fn, args):
    """场景按 --map > --scene > 步骤声明 解析, 各步骤只碰自己的 .umap。"""
    from contract.paths import SCENES
    role = args.get("scene") or fn.scene_role
    if args.get("map"):
        path = args["map"]
    elif role is None:
        path = None
    else:
        path = SCENES.get(role)
        if path is None:
            raise KeyError("未知场景角色 %r (--scene 可选: %s)"
                           % (role, ", ".join(sorted(SCENES))))
    return {"args": args, "root": _ROOT, "setup": _SETUP,
            "scene": path, "scene_role": role}


def _say(msg):
    unreal.log("[ue_stage] %s" % msg)
    try:
        print(msg)
        sys.stdout.flush()
    except Exception:
        pass


def _parse_args():
    """参数来源: 优先环境变量 MV_STAGE_ARGS (JSON 数组), 回退 sys.argv。

    UE 的 pythonscript commandlet 不转发 `--` 后的参数, 用环境变量最可靠。
    """
    env = os.environ.get("MV_STAGE_ARGS")
    raw = []
    if env:
        try:
            raw = list(json.loads(env))
        except Exception:
            raw = env.split()
    else:
        argv = sys.argv[1:]
        if "--" in argv:
            argv = argv[argv.index("--") + 1:]
        raw = argv
    args = {}
    i = 0
    while i < len(raw):
        a = raw[i]
        if a.startswith("--"):
            key = a[2:]
            val = "1"
            if i + 1 < len(raw) and not raw[i + 1].startswith("--"):
                val = raw[i + 1]
                i += 1
            args[key] = val
        i += 1
    return args


def _run_all(action, args):
    """一次 UE 启动跑完所有步骤的同一动作 (避免每步一次启动的 ~50% 中断率)。"""
    ctx = {"args": args, "root": _ROOT, "setup": _SETUP}
    results = {}
    for sid in ORDER:
        fn = STEPS[sid]
        try:
            verdict, payload = run_action(fn, action, _ctx(fn, args))
        except Exception as e:
            verdict, payload = VERDICT_FAIL, {"error": repr(e)}
        results[sid] = {"verdict": verdict, "payload": payload}
        _say("%-4s %-10s -> %s" % (sid, action, verdict))
    bad = [s for s, r in results.items() if r["verdict"] != VERDICT_PASS]
    overall = VERDICT_PASS if not bad else VERDICT_FAIL
    out = report_path("ue_stage_all_%s.txt" % action)
    with open(out, "w", encoding="utf-8") as fp:
        fp.write("action=%s\nverdict=%s\nfailed=%s\n\n" %
                 (action, overall, ",".join(bad) or "-"))
        fp.write(json.dumps(results, ensure_ascii=False, indent=1))
    write_report(out[:-4] + ".json", results, generator="ue/stages/core.py",
                 verdict=overall,
                 counts={action: len(results), "failed": len(bad)},
                 sources=[out])
    _say("ALL %s -> %s (%s)" % (action, overall, out))
    return 0 if overall == VERDICT_PASS else 1


def dispatch():
    args = _parse_args()
    unreal.log("[ue_stage] parsed args: %r" % (args,))
    if "list" in args:
        for sid in ORDER:
            fn = STEPS[sid]
            _say("%-6s %-20s scene=%-8s %s" % (
                sid, fn.step_name, fn.scene_role or "-", fn.step_desc))
        return 0

    sid = args.get("step")
    action = args.get("action", "validate")
    if sid and sid.lower() == "all":
        return _run_all(action, args)
    if not sid or sid not in STEPS:
        _say("未知步骤: %s (用 --list 查看)" % sid)
        return 2
    fn = STEPS[sid]
    try:
        ctx = _ctx(fn, args)
    except Exception as e:
        _say(str(e))
        return 2
    verdict, payload = run_action(fn, action, ctx)
    out = report_path("ue_stage_%s_%s.txt" % (sid, action))
    with open(out, "w", encoding="utf-8") as fp:
        fp.write("step=%s (%s)\naction=%s\nverdict=%s\n\n" %
                 (sid, fn.step_name, action, verdict))
        fp.write(json.dumps(payload, ensure_ascii=False, indent=1))
    write_report(out[:-4] + ".json", payload, generator="ue/stages/core.py",
                 verdict=verdict,
                 counts={action: 1},
                 sources=[out])
    _say("ue_stage %s %s -> %s (%s)" % (sid, action, verdict, out))
    _say(json.dumps(payload, ensure_ascii=False)[:800])
    return 0 if verdict == VERDICT_PASS else 1

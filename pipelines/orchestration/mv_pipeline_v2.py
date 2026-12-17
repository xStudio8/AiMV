# -*- coding: utf-8 -*-
"""MV 制作流水线 V2 · 单一顺序编排器（s01 → s11）

模块功能：用一套 sNN 阶段编号串起整支 MV 的生成与验收，取代历史上
sNN / S0-S6（song）/ S0-S4（batch）三套错位编号。状态诚实：
  - READY    纯 Python 可校验，真跑（段落表 / preset / render_config / 资产台账）
  - UE_STEP  需要 UE commandlet，--real 时才调用，否则明确 SKIP(未执行)
  - PLANNED  阶段尚未实现，明确 SKIP(未实现)，绝不报 PASS
任何 FAIL 立即停止并返回 1。

用法（Scripts/MV 下）:
  python pipelines/orchestration/mv_pipeline_v2.py --song 钢铁心跳                    # 跑到最后一个 READY 阶段
  python pipelines/orchestration/mv_pipeline_v2.py --song 钢铁心跳 --stop-at s11_render
  python pipelines/orchestration/mv_pipeline_v2.py --song 钢铁心跳 --real              # 连 UE 跑 UE_STEP
  python pipelines/orchestration/mv_pipeline_v2.py --song 钢铁心跳 --dry               # 只打印计划
  python pipelines/orchestration/mv_pipeline_v2.py --song 钢铁心跳 --json              # 结构化结果
"""
import argparse
import json
import os
import sys

_MV = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _MV not in sys.path:
    sys.path.insert(0, _MV)

# 单一事实来源：阶段顺序 + 实现状态 + 职责
# status: READY(纯Python真校验) | UE_STEP(需commandlet) | PLANNED(未实现)
PIPELINE = (
    ("s01_preprod", "READY",   "结构解析: sections.json 校验"),
    ("s02_model",   "READY",   "角色造型: character_preset 校验"),
    ("s03_rig",     "UE_STEP", "骨架绑定: 校验 mesh/骨架资产"),
    ("s04_anim",    "UE_STEP", "动画准备: 舞蹈/重定向动画资产"),
    ("s05_set",     "UE_STEP", "场景舞台: MV_Stage 与角色 Actor"),
    ("s06_pcg", "PLANNED", "程序化生成(未实现)"),
    ("s07_fx",      "PLANNED", "特效(未实现)"),
    ("s08_light",   "UE_STEP", "灯光: 三点布光资产"),
    ("s09_camera",  "UE_STEP", "相机: 镜头切分/机位"),
    ("s10_color",   "PLANNED", "色彩管理(未实现)"),
    ("s11_render",  "READY",   "渲染配置: SONG_MASTER/Master 序列键校验"),
    ("s12_post",    "PLANNED", "后期(未实现)"),
)
STAGE_IDS = tuple(s[0] for s in PIPELINE)
_SECTIONS_DIR = os.path.join(_MV, "workflow", "s01_preprod", "examples")
_PRESET_DIR = os.path.join(_MV, "asset", "config", "character_presets")
_SECTIONS_ALIASES = {"彩虹节拍": "sections.json"}


def _sections_path(song):
    return os.path.join(_SECTIONS_DIR, _SECTIONS_ALIASES.get(song, song + ".json"))


def _preset_path(song):
    return os.path.join(_PRESET_DIR, song + ".json")


def plan(stop_at=None, skip=()):
    """返回 [(id, status, desc), ...]，截到 stop_at（含），去掉 skip。"""
    stop = STAGE_IDS.index(stop_at) if stop_at in STAGE_IDS else len(STAGE_IDS) - 1
    skipped = set(skip or ())
    return [(sid, st, desc) for i, (sid, st, desc) in enumerate(PIPELINE)
            if i <= stop and sid not in skipped]


def _verify_s01(song):
    path = _sections_path(song)
    if not os.path.isfile(path):
        return False, "段落表缺失: %s" % path
    from contract import sections
    try:
        d = sections.load(path)
        errs = sections.validate(d)
    except Exception as e:
        return False, str(e)
    if errs:
        return False, "; ".join(errs)
    return True, "段落校验通过: %d 段" % len(d["sections"])


def _verify_s02(song):
    path = _preset_path(song)
    if not os.path.isfile(path):
        return False, "角色预设缺失: %s" % path
    from contract import character_preset as cp
    try:
        p = cp.load_character_preset(path)
    except Exception as e:
        return False, str(e)
    return True, "预设有效: preset_id=%s source=%s base=%s" % (
        p.preset_id, p.source, p.base_asset)


def _verify_s11(song):
    # 渲染配置契约：SONG_MASTER 必须含该歌，且 Master 路径形如 /Game/...
    rc_path = os.path.join(_MV, "workflow", "s11_render", "render_config.py")
    if not os.path.isfile(rc_path):
        return False, "render_config.py 缺失"
    import re
    with open(rc_path, encoding="utf-8") as f:
        txt = f.read()
    m = re.search(r'"%s"\s*:\s*"([^"]+)"' % re.escape(song), txt)
    if not m:
        return False, "SONG_MASTER 未配置该歌"
    seq = m.group(1)
    if not seq.startswith("/Game/"):
        return False, "Master 路径非法: %s" % seq
    return True, "渲染配置就绪: %s" % seq


_READY = {
    "s01_preprod": _verify_s01,
    "s02_model": _verify_s02,
    "s11_render": _verify_s11,
}


def run_stage(song, stage_id, status, *, real=False):
    """执行单阶段，返回 (verdict, detail)。verdict ∈ PASS/FAIL/SKIP。"""
    if status == "PLANNED":
        return "SKIP", "阶段未实现（planned）"
    if status == "UE_STEP":
        if not real:
            return "SKIP", "需 UE commandlet（--real），本次未执行"
        # UE_STEP 的真执行交给 run_stage.py / ue commandlet；这里只做存在性门禁
        script = os.path.join(_MV, "workflow", "_runner", "run_stage.py")
        return ("SKIP", "UE_STEP 需按 step 单独调度: %s" % script) if not os.path.isfile(script) \
            else ("SKIP", "UE_STEP 需 --step 逐项调度，见 workflow/_runner/run_stage.py")
    fn = _READY.get(stage_id)
    if not fn:
        return "SKIP", "无 READY 校验器"
    try:
        ok, detail = fn(song)
    except Exception as e:
        return "FAIL", "%s: %s" % (type(e).__name__, e)
    return ("PASS" if ok else "FAIL"), detail


def main(argv=None):
    p = argparse.ArgumentParser(description="MV 顺序流水线 V2 (s01→s11)")
    p.add_argument("--song", required=True)
    p.add_argument("--stop-at", choices=STAGE_IDS, default=STAGE_IDS[-1])
    p.add_argument("--skip", default="")
    p.add_argument("--dry", action="store_true")
    p.add_argument("--real", action="store_true", help="允许 UE_STEP 真调度")
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)

    skip = tuple(s.strip() for s in args.skip.split(",") if s.strip())
    stages = plan(args.stop_at, skip)
    if args.dry:
        for sid, st, desc in stages:
            print("[V2] DRY %-16s %-8s %s" % (sid, st, desc))
        return 0

    results = []
    for sid, st, desc in stages:
        verdict, detail = run_stage(args.song, sid, st, real=args.real)
        results.append({"stage": sid, "status": st, "verdict": verdict,
                        "detail": detail})
        if not args.json:
            print("[V2] %-16s %-8s %-4s %s" % (sid, st, verdict, detail))
        if verdict == "FAIL":
            break

    summary = {
        "song": args.song,
        "stages": len(results),
        "pass": sum(1 for r in results if r["verdict"] == "PASS"),
        "fail": sum(1 for r in results if r["verdict"] == "FAIL"),
        "skip": sum(1 for r in results if r["verdict"] == "SKIP"),
        "results": results,
    }
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        print("[V2] SUMMARY song=%s pass=%d fail=%d skip=%d" % (
            args.song, summary["pass"], summary["fail"], summary["skip"]))
    return 1 if summary["fail"] else 0


if __name__ == "__main__":
    raise SystemExit(main())

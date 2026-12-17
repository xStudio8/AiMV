# -*- coding: utf-8 -*-
r"""端到端健康检查（规范阶段：质量控制）——管线全链质检。
（原 blender/pipeline/check.py）

python qa/check_pipeline.py（纯 stdlib）
"""
import json
import os

_MV_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
_PROJECT = os.path.dirname(_MV_ROOT)
SHOTS = os.path.join(_PROJECT, "MV", "pro", "shots")
BD = os.path.join(SHOTS, "shots_breakdown.json")
UE_SCRIPTS = [os.path.join(_MV_ROOT, "workflow", "s11_render", "ue_seq_template.py"),
              os.path.join(_MV_ROOT, "workflow", "s01_preprod", "handoff_verify.py")]
# 双角色缓存校验（eng-audit P1：Natasha 实存；SourMiku 缓存待导出后加入）
ABCS = [
    os.path.join(_PROJECT, "MV", "pro", "lib", "char", "Natasha", "cache",
                 "CH_SK_Natasha_Baseball_Idle.abc"),
]


def log(m):
    print("[E2E] %s" % m, flush=True)


def main():
    plan = json.load(open(BD, encoding="utf-8"))
    shots = plan["shots"]
    issues = []

    # ① 拆分一致性
    for i in range(len(shots) - 1):
        if shots[i]["frame_end"] > shots[i + 1]["frame_start"]:
            issues.append("段边界重叠 @%s" % shots[i]["shot_id"])
    log("① 拆分一致性：段=%d" % len(shots))

    # ② 段工程健康（Link 工程体积小是设计使然，阈值 50KB）
    for s in shots:
        fp = os.path.join(SHOTS, s["shot_id"], s["shot_id"] + ".blend")
        if not os.path.isfile(fp) or os.path.getsize(fp) < 5e4:
            issues.append("%s 段工程缺失/过小" % s["shot_id"])
        if not os.path.isdir(os.path.join(SHOTS, s["shot_id"], "Render")):
            issues.append("%s 无 Render 目录" % s["shot_id"])
    log("② 段工程检查完成")

    # ③ 渲染存档
    nfull = 0
    for s in shots:
        fd = os.path.join(SHOTS, s["shot_id"], "Render", "full")
        if os.path.isdir(fd):
            nfull += len([f for f in os.listdir(fd) if f.endswith(".png")])
    log("③ 渲染存档：%d 帧" % nfull)

    # ④ ABC 缓存（双角色参数化）
    abc_ok = True
    for a in ABCS:
        if not (os.path.isfile(a) and os.path.getsize(a) > 1e5):
            abc_ok = False
            issues.append("ABC 缓存缺失: %s" % os.path.basename(a))
    log("④ ABC 缓存：%s" % ("✓" if abc_ok else "缺失"))

    # ⑤ UE 脚本语法
    import ast
    for u in UE_SCRIPTS:
        try:
            ast.parse(open(u, encoding="utf-8").read())
        except SyntaxError:
            issues.append("%s 语法错误" % os.path.basename(u))
    log("⑤ UE 脚本语法：完成")

    # ⑥ 切镜范围
    oor = sum(1 for s in shots for c in s["cuts"]
              if not (s["frame_start"] <= c["frame"] <= s["frame_end"]))
    if oor:
        issues.append("cuts 越界 %d 处" % oor)
    log("⑥ 切镜范围：完成")

    log("ISSUES=%d" % len(issues))
    for x in issues:
        log("  ⚠ %s" % x)
    log("VERDICT=%s" % ("PASS" if not issues else "FAIL"))


main()

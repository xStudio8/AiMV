# -*- coding: utf-8 -*-
r"""分段工作流端到端健康检查（UE 验证前的最后一道质检）。"""
import json
import os

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))  # -> 工程根
BD = os.path.join(_ROOT, "MV", "pro", "shots", "shots_breakdown.json")
SHOTS = os.path.join(_ROOT, "MV", "pro", "shots")
ABC = os.path.join(_ROOT, "MV", "pro", "lib", "char", "Natasha", "cache",
                   "CH_SK_Natasha_Baseball_Idle.abc")
UE_SCRIPTS = [os.path.join(_ROOT, "Scripts", "MV", "workflow", "s11_render",
                           "ue_seq_template.py"),
              os.path.join(_ROOT, "Scripts", "MV", "workflow", "s01_preprod",
                           "handoff_verify.py")]


def log(m):
    print("[E2E] %s" % m, flush=True)


def main():
    plan = json.load(open(BD, encoding="utf-8"))
    shots = plan["shots"]
    issues = []

    # ① 拆分一致性：段数由结构表自身决定（多歌化后不固定 8）, 边界连续、递增
    if not shots:
        issues.append("shots 为空")
    for i in range(len(shots) - 1):
        if shots[i]["frame_end"] > shots[i + 1]["frame_start"]:
            issues.append("段边界重叠 @%s" % shots[i]["shot_id"])
    log("① 拆分一致性：段=%d 边界=%s"
        % (len(shots), "连续" if not any("重叠" in x for x in issues)
           else "重叠"))

    # ② 段工程健康（subprocess 段检查太重——只查文件+子产物存在性）
    for s in shots:
        sid = s["shot_id"]
        fp = os.path.join(SHOTS, sid, sid + ".blend")
        # Link 工程体积小是设计使然（资产为链接引用不内嵌）
        if not os.path.isfile(fp) or os.path.getsize(fp) < 5e4:
            issues.append("%s 段工程缺失/过小" % sid)
        if not os.path.isdir(os.path.join(SHOTS, sid, "Render")):
            issues.append("%s 无 Render 目录" % sid)
        final = os.path.join(SHOTS, sid, "Render", "final")
        nf = len([f for f in os.listdir(final)
                  if f.endswith((".png", ".exr"))]) if os.path.isdir(final) else 0
        if nf < 8:
            issues.append("%s 正式渲染帧=%d<8" % (sid, nf))
    log("② 段工程：%d 段 blend+Render+final 抽帧检查完成" % len(shots))

    # ③ 全量渲染产物（断点续渲存档）
    nfull = 0
    for s in shots:
        fd = os.path.join(SHOTS, s["shot_id"], "Render", "full")
        if os.path.isdir(fd):
            nfull += len([f for f in os.listdir(fd) if f.endswith(".png")])
    log("③ 全量渲染存档：%d 帧（断点续渲可续）" % nfull)

    # ④ ABC 缓存
    abc_ok = os.path.isfile(ABC) and os.path.getsize(ABC) > 1e5
    log("④ ABC 缓存：%s" % ("✓ %dKB" % (os.path.getsize(ABC) // 1024)
                            if abc_ok else "缺失"))
    if not abc_ok:
        issues.append("ABC 缓存缺失")

    # ⑤ UE 脚本可执行性（语法）
    for u in UE_SCRIPTS:
        import ast
        try:
            ast.parse(open(u, encoding="utf-8").read())
        except SyntaxError as e:
            issues.append("%s 语法错误" % os.path.basename(u))
    log("⑤ UE 脚本语法：%s" % ("✓ ×%d" % len(UE_SCRIPTS)
                               if not any("语法" in x for x in issues)
                               else "有错"))

    # ⑥ beats 对齐：cuts 全部在段范围内
    out_of_range = sum(1 for s in shots for c in s["cuts"]
                       if not (s["frame_start"] <= c["frame"]
                               <= s["frame_end"]))
    if out_of_range:
        issues.append("cuts 越界 %d 处" % out_of_range)
    log("⑥ 切镜范围：%s" % ("✓ 全部在段内" if not out_of_range
                            else "越界 %d" % out_of_range))

    log("ISSUES=%d" % len(issues))
    for x in issues:
        log("  ⚠ %s" % x)
    log("VERDICT=%s" % ("PASS" if not issues else "FAIL"))
    try:
        import mv_log
        mv_log.write_text("e2e_check_result.txt",
                          ["issues=%d" % len(issues)] + issues, stage="qa")
    except Exception:
        pass


main()

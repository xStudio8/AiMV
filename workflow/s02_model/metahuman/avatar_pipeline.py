# -*- coding: utf-8 -*-
"""角色自动化管线调度器 (设计: Docs/角色自动化管线设计.md)。

编排既验证脚本, 六阶段 S1..S7, 状态幂等, 失败即停, 报告落盘。

用法:
  python avatar_pipeline.py <角色名> --pipeline arp|cc5|premade --source <模型.fbx> \
      [--force] [--dry-run] [--skip S3,S5] [--assume-rig] [--manual-rig] [--song <键>] [--skip-doctor]

动作前读 Blender 侧落盘的 doctor 报告（ue.preflight.check_cache）；只有 --dry-run 跳过门禁。

环境变量沿用各脚本约定: CC5_BRIDGE_TOKEN / CC5_READ_ONLY / CC5_ALLOW_EXPERIMENTAL /
MV_MIN_COMMIT_GB / MV_UE_CMD / WARDROBE_SONG。
"""
import argparse
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(HERE)))))  # 工程根
sys.path.insert(0, HERE)
from mv_log import report_path  # noqa: E402
from ue.preflight import check_cache  # noqa: E402
import mv_report  # noqa: E402  统一报告契约（与 cc5_pipeline 共用一套判定）

_MV_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))  # Scripts/MV
if _MV_ROOT not in sys.path:
    sys.path.insert(0, _MV_ROOT)
try:
    from contract.paths import BLENDER_CMD as _BLENDER_CMD, UE_CMD as _UE_CMD
except Exception:  # contract 缺失时 env 兜底
    _BLENDER_CMD = os.environ.get("MV_BLENDER", "")
    _UE_CMD = os.environ.get("MV_UE_CMD", "")
BLENDER = os.environ.get("MV_BLENDER") or _BLENDER_CMD
UE_CMD = os.environ.get("MV_UE_CMD") or _UE_CMD
UPROJECT = os.path.join(PROJ, "VirtualStudio.uproject")

L = []


def log(m):
    print("[AVP] %s" % m)
    L.append(str(m))


def flush_report(name="AvatarPipe_result"):
    p = report_path(name + ".txt")
    with open(p, "w", encoding="utf-8") as f:
        f.write("\n".join(L))
    log("report: %s" % p)


def fresh(path, newer_than=None):
    if not os.path.isfile(path):
        return False
    if newer_than and os.path.getmtime(path) < newer_than - 1:
        return False
    return True


def run(cmd, timeout=1800, env_extra=None):
    env = dict(os.environ)
    if env_extra:
        env.update(env_extra)
    log("run: %s" % " ".join(cmd[:6]) + (" ..." if len(cmd) > 6 else ""))
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=timeout, env=env)
    tail = ((p.stdout or "") + "\n" + (p.stderr or "")).strip()
    if tail:
        log("  exit=%s | %s" % (p.returncode, tail[-500:].replace("\n", " | ")))
    return p.returncode, tail


# ---------------- S0 前置 ----------------

def s0_precheck(pipeline, source):
    checks = []
    checks.append(("uproject", os.path.isfile(UPROJECT)))
    checks.append(("blender.exe", os.path.isfile(BLENDER)))
    checks.append(("UE commandlet", os.path.isfile(UE_CMD)))
    if pipeline in ("arp", "cc5"):
        checks.append(("source fbx", os.path.isfile(source)))
    checks.append(("outfit_map.json", os.path.isfile(os.path.join(HERE, "..", "..", "..", "contract", "outfit_map.json"))))
    bad = [n for n, ok in checks if not ok]
    for n, ok in checks:
        log("S0 %-16s %s" % (n, "OK" if ok else "MISSING"))
    return not bad, bad


# ---------------- 各阶段 ----------------

def s1_prep(name, source, force):
    out_dir = os.path.join(PROJ, "Assets", "CC5", "CC5_prep", name)
    out_fbx = os.path.join(out_dir, name + ".fbx")
    if not force and fresh(out_fbx, newer_than=os.path.getmtime(source)):
        log("S1 skip (产物新鲜: %s)" % out_fbx)
        return out_fbx, True
    script = os.path.join(HERE, "vendor", "cc5", "blender_prep_for_cc.py")
    rc, _ = run([BLENDER, "-b", "--python", script, "--",
                 "--input", os.path.abspath(source), "--name", name,
                 "--out-root", os.path.join(PROJ, "Assets", "CC5", "CC5_prep")],
                timeout=600)
    ok = rc == 0 and fresh(out_fbx)
    # 消费清洗报告: 面数/部件非零才算真产出 (blender_prep_for_cc.py 写 prep_report.json)
    report = os.path.join(out_dir, "prep_report.json")
    if os.path.isfile(report):
        try:
            with open(report, encoding="utf-8") as f:
                prep = json.load(f)
            if not (prep.get("total_polys", 0) > 0 and prep.get("parts")):
                log("S1 [err] prep_report 异常: polys=%r parts=%r"
                    % (prep.get("total_polys"), prep.get("parts")))
                ok = False
        except Exception as e:
            log("S1 [warn] prep_report.json 解析失败 (%s), 按旧判定" % e)
    else:
        log("S1 [warn] prep_report.json 缺失 (%s), 按旧判定 (rc+mtime)" % report)
    return out_fbx, ok


def s2_rig(pipeline, name, assume, manual_rig=False, source=""):
    if pipeline == "premade":
        # premade 产物: 手工放置的 Assets/CC5/<名>/<名>.fbx (S4 import_cc5 扫描该根)
        src_cc5 = os.path.join(PROJ, "Assets", "CC5", name, name + ".fbx")
        src_m = os.path.getmtime(source) if source and os.path.isfile(source) else None
        if not fresh(src_cc5, newer_than=src_m):
            log("S2 [err] premade 产物缺失或未更新: %s "
                "(需手工放置 FBX, 且不旧于 --source)" % src_cc5)
            return False
        log("S2 skip (premade 产物就绪: %s)" % src_cc5)
        return True
    if pipeline == "arp" and not manual_rig:
        # 无头绑定 (v3 已验证: Tifa/初音 双模型 match 345 骨 + bind 成功)
        src_fbx = os.path.join(PROJ, "Assets", "CC5", "CC5_prep", name, name + ".fbx")
        if not os.path.isfile(src_fbx):
            log("S2 [err] 清洗产物缺失: %s" % src_fbx)
            return False
        script = os.path.join(HERE, "vendor", "cc5", "arp_headless_bind.py")
        rc, _ = run([BLENDER, "-b", "--factory-startup", "--python", script, "--", src_fbx], timeout=1800)
        bound = os.path.join(PROJ, "Assets", "CC5", "CC5_prep", name, name + "_arp_bound.fbx")
        # 绑定产物必须比源文件新, 防止误用旧产物
        if rc == 0 and fresh(bound, newer_than=os.path.getmtime(src_fbx)):
            # 复制到 Assets/CC5/<名>/ 供 S4 导入与 S5 重定向 (import_cc5 扫描该根)
            import shutil
            ue_dir = os.path.join(PROJ, "Assets", "CC5", name)
            os.makedirs(ue_dir, exist_ok=True)
            ue_fbx = os.path.join(ue_dir, name + ".fbx")
            shutil.copyfile(bound, ue_fbx)
            log("S2 无头绑定 OK: %s -> %s" % (bound, ue_fbx))
            return True
        log("S2 [err] 无头绑定失败 (可用 --manual-rig 回退 GUI 向导)")
        return False
    log("S2 绑骨: %s" % ("ARP Smart 向导" if pipeline == "arp" else "CC5 AccuRIG"))
    log("    [人工] 在 GUI 完成绑定向导后回车 (自动化边界, 实证 4 处 viewport 依赖)")
    if assume:
        # --assume-rig 不再无条件放行: 产物必须真实存在且比源文件新
        bound = os.path.join(PROJ, "Assets", "CC5", "CC5_prep", name, name + "_arp_bound.fbx")
        src_m = os.path.getmtime(source) if source and os.path.isfile(source) else None
        if not fresh(bound, newer_than=src_m):
            log("S2 [err] --assume-rig 但绑定产物缺失或未更新: %s" % bound)
            return False
        log("    (--assume-rig: 产物已就绪 %s)" % bound)
        return True
    try:
        input("    完成后回车继续...")
        return True
    except EOFError:
        log("    [err] 无交互 stdin; 自动化请加 --assume-rig (产物已就绪时)")
        return False


def parse_export_result(tail):
    """从 export_cc5.py 的 stdout 解析 'export result: {...}' JSON 行。

    export_cc5.py 不写落盘报告, 其 stdout 的 export result JSON 就是本次运行的
    ok 字段来源; 返回 None 表示解析不到 (报告缺失, 走旧判定)。
    """
    import re
    m = re.search(r"export result: (\{.*\})", tail or "")
    if not m:
        return None
    try:
        return json.loads(m.group(1))
    except Exception:
        return None


def s3_cc5_export(name, assume, force):
    src_cc5 = os.path.join(PROJ, "Assets", "CC5", name, name + ".fbx")
    t0 = time.time()
    if not force and fresh(src_cc5):
        log("S3 skip (产物存在: %s)" % src_cc5)
        return True
    script = os.path.join(HERE, "vendor", "cc5", "export_cc5.py")
    env = {"CC5_READ_ONLY": "0", "CC5_ALLOW_EXPERIMENTAL": "1"}
    rc, tail = run([sys.executable, script, name], timeout=600, env_extra=env)
    # 优先消费导出报告 (export result JSON 的 success 字段) + 目标文件 mtime 新
    info = parse_export_result(tail)
    if info is not None:
        ok = bool(info.get("success")) and fresh(src_cc5, newer_than=t0)
    else:
        # 报告缺失/解析不到: 回退旧 stdout 子串判定
        log("S3 [warn] 未解析到 export result 报告, 回退 stdout 子串判定")
        ok = "FBX 已落盘" in tail and fresh(src_cc5, newer_than=t0)
    if not ok:
        log("S3 [err] CC5 导出未产出 (桥离线或 CC5 无角色; 需 CC5 在线开角色)")
    return ok


def s4_ue_import(name, force):
    t0 = time.time()
    report = report_path("CC5Import_result.json")

    def report_problems(path, run_start=None):
        # 与 cc5_pipeline.py 共用 mv_report：指纹 / epoch-mtime / 完整运行 /
        # verdict / 语义一次性重算，不再各写一套 getmtime 阈值与 status 解析。
        payload, verdict, problems = mv_report.read_report(
            path, run_start=run_start, max_age_seconds=86400,
            strict_warn=False)
        if verdict != mv_report.VERDICT_PASS:
            return problems
        return mv_report.cc5_import_problems(payload, role=name)

    if not force and os.path.isfile(report):
        problems = report_problems(report)
        if not problems:
            log("S4 skip (%s 已导入；复用 24h 内已验证报告, 本次未复验)" % name)
            return True
        log("S4 [warn] 复用报告不成立(%s)，改为重跑 UE 导入"
            % "; ".join(problems))
    script = os.path.join(HERE, "vendor", "cc5", "import_cc5.py")
    # 走到重跑分支说明报告不可复用；强制重导才能产生真实 OK 记录，
    # 否则资产已存在时 import_cc5 全 SKIP，报告判 FAIL 后再重跑会死循环。
    rc, _ = run([UE_CMD, UPROJECT, "-run=pythonscript", "-script=" + script,
                 "-unattended", "-nopause", "-nosplash"], timeout=1800,
                env_extra={"CC5_FORCE": "1"})
    if rc != 0 or not os.path.isfile(report):
        log("S4 [err] UE 导入失败 (rc=%s)" % rc)
        return False
    problems = report_problems(report, run_start=t0)
    log("S4 import: %s" % ("OK" if not problems else "; ".join(problems)))
    return not problems


def s5_retarget(name, force):
    """S5 动画复用: GASP 样本动画批量重定向到 ARP 骨架 (全 commandlet)。
    mesh 跨骨架烘焙仍需 GUI 一次 ExecuteBatchRetarget (统一骨架闭环)。"""
    script = os.path.join(HERE, "vendor", "cc5", "retarget_anim_gasp_batch.py")
    limit = os.environ.get("GASP_LIMIT", "20")
    rc, _ = run([UE_CMD, UPROJECT, "-run=pythonscript", "-script=" + script,
                 "-unattended", "-nopause", "-nosplash"],
                timeout=3600, env_extra={"GASP_LIMIT": limit, "ARP_ROLE": name})
    if rc != 0:
        log("S5 [err] 动画批量重定向失败 (GASP_LIMIT=%s)" % limit)
        return False
    anim_dir = os.path.join(PROJ, "Content", "CC5", name, "Anim")
    n = len(os.listdir(anim_dir)) if os.path.isdir(anim_dir) else 0
    # 追加静止陷阱抽查: 解析本次运行日志中的 moving 统计行 (retarget_anim_gasp_batch 落盘)
    log_dir = os.path.join(HERE, "..", "..", "..", "..", "..", "Saved", "MV", "Log")
    moving = None
    if os.path.isdir(log_dir):
        candidates = []
        for d in os.listdir(log_dir):
            lp = os.path.join(log_dir, d, "_rtg_anim_batch.log")
            if os.path.isfile(lp):
                candidates.append(lp)
        if candidates:
            lp = max(candidates, key=os.path.getmtime)  # 本次运行 = 最新一份日志
            try:
                import re
                check = None
                with open(lp, encoding="utf-8", errors="replace") as f:
                    for line in f:
                        m = re.search(r"moving_check sample=(\d+) moving=(\d+) still=(\d+)", line)
                        if m:
                            check = (int(m.group(1)), int(m.group(2)), int(m.group(3)))
                if check is not None:
                    # retarget_anim_gasp_batch 抽样行: still>0 = 有静止产物 (静止陷阱)
                    moving = check[1]
                    if check[0] == 0:
                        moving = None  # SKIPPED (本次无新产物), 按旧判定
                    elif check[2] > 0:
                        log("S5 [err] moving_check sample=%d moving=%d still=%d: "
                            "有静止产物 (静止陷阱), 判失败" % check)
                        return False
            except Exception as e:
                log("S5 [warn] 重定向日志读取失败 (%s), 按旧判定" % e)
        else:
            log("S5 [warn] 未找到 _rtg_anim_batch.log, moving 抽查跳过, 按旧判定")
    if moving is not None:
        if moving <= 0:
            log("S5 [err] moving=%d: 产物疑似全静止 (静止陷阱), 判失败" % moving)
            return False
        log("S5 moving 抽查: %d 条骨轨有运动" % moving)
    log("S5 动画批量 OK: %s 支落盘 %s/Anim/ (GASP_LIMIT=%s)" % (n, name, limit))
    if n == 0:
        return False
    log("S5 mesh 烘焙 (统一骨架闭环) 需 GUI 一次 ExecuteBatchRetarget — 引导完成")
    return True


def s6_slots(name):
    script = os.path.join(HERE, "vendor", "cc5", "ue_wardrobe_slots.py")
    log("S6 槽位+捏脸: UE 编辑器会话内执行 (Possessable 铁律)")
    log("    exec(open(r'%s', encoding='utf-8').read())" % script)
    return True  # 引导阶段; 编辑器内执行由人工/后续 GUI 自动化


def gen_editor_bat(name, song):
    """S6 一键包: 生成 bat 启动 UE 编辑器并自动执行槽位+捏脸脚本 (Possessable 仅 GUI 会话创建可解析)。

    门禁边界: 这个 bat 只在编辑器会话里改 Sequencer 槽位 / 捏脸, 既不导出也不导入 FBX,
    属于 GUI 内人工步骤, 不单独接 doctor；本编排真正产出 / 导入 FBX 的 S3、S4
    已在 main() 里受门禁保护。若后续让它直接触发导出, 必须同步补门禁。
    """
    slot_script = os.path.join(HERE, "vendor", "cc5", "ue_wardrobe_slots.py")
    out_bat = os.path.join(HERE, "..", "..", "..", "..", "editor_run_%s.bat" % name)
    env_pre = ("set WARDROBE_SONG=%s\r\n" % song) if song else ""
    with open(out_bat, "w", encoding="gbk", errors="replace") as f:
        f.write("@echo off\r\n")
        f.write(env_pre)
        f.write('start "" "%s" "%s" -ExecutePythonScript="%s"\r\n' % (UE_CMD.replace("Cmd.exe", "exe"), UPROJECT, slot_script))
        f.write("echo UE editor launching with slot script...\r\n")
    log("S6 editor bat: %s (song=%s)" % (out_bat, song or "ALL"))
    return out_bat


def s7_verify():
    script = os.path.join(HERE, "..", "..", "..", "tools", "_flow_consistency_check.py")
    rc, tail = run([sys.executable, script], timeout=600)
    ok = rc == 0
    log("S7 一致性检查: %s" % ("PASS" if ok else "FAIL"))
    return ok


# ---------------- 主流程 ----------------

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("name")
    ap.add_argument("--pipeline", required=True, choices=("arp", "cc5", "premade"))
    ap.add_argument("--source", default="", help="外部模型 FBX (arp/cc5 必填)")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--assume-rig", action="store_true", help="S2 产物已就绪时跳过人工确认")
    ap.add_argument("--manual-rig", action="store_true", help="S2 回退 GUI 向导 (复杂模型/无头绑定失败时)")
    ap.add_argument("--song", default="", help="S6 一键包的歌曲配置键 (outfit_map.json 的键)")
    ap.add_argument("--skip", default="", help="跳过阶段, 逗号分隔如 S3,S5")
    ap.add_argument("--skip-doctor", action="store_true",
                    help="显式跳过 UE FBX 导出契约前置门禁（会打印告警）")
    args = ap.parse_args()
    skip = set(x.strip().upper() for x in args.skip.split(",") if x.strip())

    log("==== Avatar Pipeline: %s (%s) ====" % (args.name, args.pipeline))
    ok, bad = s0_precheck(args.pipeline, args.source)
    if not ok:
        log("S0 [err] 前置缺失: %s — 中止" % bad)
        flush_report()
        return 2
    if args.pipeline in ("arp", "cc5") and not args.source:
        log("S0 [err] arp/cc5 需要 --source")
        flush_report()
        return 2

    steps = []
    if args.pipeline == "premade":
        log("premade 路线: 使用 UE 已有角色, 跳过 S1 清洗/S2 绑骨/S3 导出/S5 重定向")
    else:
        steps.append(("S1", lambda: s1_prep(args.name, args.source, args.force)[1]))
        steps.append(("S2", lambda: s2_rig(args.pipeline, args.name, args.assume_rig,
                                           manual_rig=args.manual_rig, source=args.source)))
    if args.pipeline == "cc5":
        steps.append(("S3", lambda: s3_cc5_export(args.name, args.assume_rig, args.force)))
    steps.append(("S4", lambda: s4_ue_import(args.name, args.force)))
    if args.pipeline == "arp":
        steps.append(("S5", lambda: s5_retarget(args.name, args.force)))
    steps.append(("S6", lambda: bool(gen_editor_bat(args.name, args.song))))
    steps.append(("S7", lambda: s7_verify()))

    if args.dry_run:
        log("DRY-RUN 计划: %s" % " -> ".join(s for s, _ in steps if s not in skip))
        flush_report()
        return 0

    # 只读的 dry-run 已提前返回；真正跑 S1..S7（含 S3 FBX 导出 / S4 UE 导入）前
    # 必须先过 UE FBX 导出契约门禁。异常由 __main__ 顶层统一写报告并以 1 退出。
    check_cache(PROJ, skip=args.skip_doctor, caller="avatar_pipeline")

    for tag, fn in steps:
        if tag in skip:
            log("---- %s SKIP (--skip)" % tag)
            continue
        log("---- %s" % tag)
        if not fn():
            log("[err] %s 失败, 中止 (失败不落盘脏产物)" % tag)
            flush_report()
            return 1
    log("==== PIPELINE DONE: %s ====" % args.name)
    flush_report()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        log("[err] 中断")
        flush_report()
        sys.exit(130)
    except Exception as exc:
        log("[err] %s: %s" % (type(exc).__name__, exc))
        flush_report()
        sys.exit(1)

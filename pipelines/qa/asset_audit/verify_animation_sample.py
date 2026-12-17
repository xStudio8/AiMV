# -*- coding: utf-8 -*-
"""AnimationSampleAudit：UE 官方动画短片 /Game/AnimationSample 体检。

与 verify_character_assets / verify_mv_assets 同源（asset-audit/v1）：
  1. 外部真值：现场 os.walk + open('rb') 重算，绝不读报告 payload 当输入；
  2. 共享层 uasset_probe 提供 magic / 头部版本 / 双相位字符串；
  3. 报告走 mv_report envelope（无密钥指纹 + 逐项重算 + 自验）；
  4. 负例注入自证（tempfile 沙盒，绝不写 Content/）；
  5. 禁删（AGENTS.md:6）：只登记/分类，不删任何资产。

范围聚焦「动画短片能否正确播放 / 官方样本是否完好」，不扫描全工程。
"""
from __future__ import annotations
import argparse, fnmatch, json, os, re, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import uasset_probe as P
import mv_log, mv_report

GEN = "AnimationSampleAudit"
STEM = "AnimationSampleAudit_result"
ANIM_ROOT = "AnimationSample"
ENTRY_LEVEL = os.path.join(ANIM_ROOT, "Episodes", "02_intro_beta", "Intro_Beta_Master_lvl.umap")
ENTRY_SEQ = os.path.join(ANIM_ROOT, "Episodes", "02_intro_beta", "Intro_Beta_Edit.uasset")
CHARACTERS = ["ch_alpha_ue", "ch_beta_ue", "ch_delta_ue", "ch_gamma_ue", "ch_omega_ue", "ch_robot_ue"]
SHOT_DIR = os.path.join(ANIM_ROOT, "Episodes", "02_intro_beta")
SHOT_GLOB = os.path.join(SHOT_DIR, "02_010_*_Seq.uasset")
MIN = P.MIN_ASSET_BYTES
REQUIRED = ("sample_root_present", "short_film_entry_present", "character_rigs_present",
            "package_integrity", "master_edit_shots_resolvable")
KNOWN_LIMITS = [
    "原始字节字符串扫描 ≠ UE 反序列化：本模块只核对包 magic / 头部版本 / 大小，不解析 "
    "FName/Import/Export 表；关卡与序列能否在引擎内真正播放需打开 UE Editor 验证。",
    "payload_sha256 为无密钥 SHA256，主动改完再重签并对齐 mtime 仍可伪造；sources / "
    "run_start 只是带外时序证据，不是密码学来源证明。",
    "官方样本（Epic Animation Sample）属第三方内容，本检查只判定其是否完好落盘，不对其 "
    "动画/绑定质量做评判；缺失 rig 之类只登记 WARN，不做硬性失败。",
    "分镜「数量」完整性（是否有分镜被删）无法靠静态扫描判定——不知道总剪辑预期引用哪几镜；"
    "需打开 UE Editor 加载 Intro_Beta_Edit 逐一确认所有分镜绑定存在并播放。",
]


def _pb(problems, pid, level, detail, count=1):
    problems.append({"id": pid, "level": level, "detail": detail, "count": count})


def _ck(checks, k, v):
    checks[k] = v


def _glob_rel(content_root, pattern):
    """简单 glob：pattern 用 / 分隔，支持单层 *；返回相对 content_root 的命中路径。"""
    base = os.path.join(content_root, pattern.split("*", 1)[0].rstrip("/"))
    if not os.path.isdir(base):
        return []
    tail = pattern.split("*", 1)[1] if "*" in pattern else ""
    pat = "*" + tail
    out = []
    for dp, _, fns in os.walk(base):
        for fn in fns:
            if fnmatch.fnmatch(fn, pat) or (not tail and fnmatch.fnmatch(fn, pat + "*")):
                out.append(os.path.join(dp, fn))
    return out


def run_audit(content_root, run_start, now_ts):
    checks = {k: "FAIL" for k in REQUIRED}
    problems = []
    clas = {"hard_defect": [], "manual_cleanup": [], "live_reference": [],
            "content_signal": [], "unresolved": [], "plugin_sample": [], "note": []}
    root = os.path.join(content_root, ANIM_ROOT)
    facts = {"scope": ANIM_ROOT, "content_root": content_root,
             "entry_level": ENTRY_LEVEL, "entry_sequence": ENTRY_SEQ}
    if not os.path.isdir(root):
        _pb(problems, "sample_root_missing", "FAIL",
            "/Game/AnimationSample 目录不存在（期望落盘于 Content/AnimationSample）")
        clas["hard_defect"].append("sample_root_missing")
        _ck(checks, "sample_root_present", "FAIL")
        payload = _payload(checks, problems, clas, facts, run_start, "FAIL")
        return _finish(payload, run_start, now_ts)

    _ck(checks, "sample_root_present", "PASS")

    # ② 短片主入口：主关卡 + 总剪辑序列 必须存在且 magic 合法
    entry_paths = [os.path.join(content_root, ENTRY_LEVEL),
                   os.path.join(content_root, ENTRY_SEQ)]
    bad_entry = []
    for p in entry_paths:
        if not os.path.isfile(p):
            bad_entry.append(os.path.relpath(p, content_root) + " (缺失)")
            continue
        r = P.scan_asset(p)
        if not r["magic_ok"] or r["size"] < MIN:
            bad_entry.append(os.path.relpath(p, content_root) + " (magic/大小异常)")
    if bad_entry:
        _pb(problems, "short_film_entry_invalid", "FAIL",
            "短片主入口缺失或包损坏：" + "; ".join(bad_entry), len(bad_entry))
        clas["hard_defect"].append("short_film_entry_invalid x%d" % len(bad_entry))
        _ck(checks, "short_film_entry_present", "FAIL")
    else:
        _ck(checks, "short_film_entry_present", "PASS")
    facts["entry_level_size"] = (os.path.getsize(entry_paths[0]) if os.path.isfile(entry_paths[0]) else 0)
    facts["entry_sequence_size"] = (os.path.getsize(entry_paths[1]) if os.path.isfile(entry_paths[1]) else 0)

    # ③ 角色 rig：6 个角色目录各应至少有 1 个 Rigs/*.uasset
    rig_missing = []
    rig_present = []
    for ch in CHARACTERS:
        rg = os.path.join(content_root, ANIM_ROOT, "Assets", "characters", ch, "Rigs")
        files = [f for f in os.listdir(rg) if f.lower().endswith(".uasset")] if os.path.isdir(rg) else []
        if files:
            rig_present.append(ch)
        else:
            rig_missing.append(ch)
    if rig_missing:
        _pb(problems, "character_rig_missing", "WARN",
            "角色目录缺少 Control Rig（需人工核对是否影响短片）：" + ", ".join(rig_missing),
            len(rig_missing))
        clas["manual_cleanup"].append("character_rig_missing x%d" % len(rig_missing))
        _ck(checks, "character_rigs_present", "WARN")
    else:
        _ck(checks, "character_rigs_present", "PASS")
    facts["character_rigs"] = {"present": rig_present, "missing": rig_missing}

    # ④ 包完整性：全树扫描 bad_magic / 0 字节 / <1KB
    recs = P.scan_tree(root)
    bad = [r for r in recs
           if not r["magic_ok"] or r["size"] == 0 or r["size"] < MIN]
    if bad:
        _pb(problems, "package_integrity", "FAIL",
            "官方样本内存在损坏/空/过小资产 (magic 非法或 size<%d)：详见 facts" % MIN, len(bad))
        clas["hard_defect"].append("package_integrity x%d" % len(bad))
        _ck(checks, "package_integrity", "FAIL")
    else:
        _ck(checks, "package_integrity", "PASS")
    facts["total_assets"] = len(recs)
    facts["bad_assets"] = [os.path.relpath(r["path"], content_root) for r in bad]

    # ⑤ 总剪辑引用的分镜必须落盘存在（缺镜=短片断裂）；分镜本身的损坏由 ④ package_integrity 覆盖
    seq_path = os.path.join(content_root, ENTRY_SEQ)
    shot_unres = []
    if os.path.isfile(seq_path):
        rs = P.scan_asset(seq_path)
        prefix = "/Game/" + ANIM_ROOT.replace("\\", "/") + "/Episodes/02_intro_beta/"
        for ref in (rs.get("game_refs") or ()):
            ref = ref.replace("\\", "/")
            if ref.startswith(prefix) and re.search(r"02_010_\d+_Seq/?$", ref):
                if P.game_ref_to_disk(ref, content_root) is None:
                    shot_unres.append(ref)
    if shot_unres:
        _pb(problems, "master_edit_shot_missing", "FAIL",
            "总剪辑引用的分镜缺失（短片将断裂）：" + "; ".join(shot_unres[:20]),
            len(shot_unres))
        clas["hard_defect"].append("master_edit_shot_missing x%d" % len(shot_unres))
        _ck(checks, "master_edit_shots_resolvable", "FAIL")
    else:
        _ck(checks, "master_edit_shots_resolvable", "PASS")
    facts["shot_sequence_count"] = len(_glob_rel(content_root, SHOT_GLOB))

    verdict = ("PASS" if all(v == "PASS" for v in checks.values())
               else "FAIL")
    payload = _payload(checks, problems, clas, facts, run_start, verdict)
    return _finish(payload, run_start, now_ts)


def _payload(checks, problems, clas, facts, run_start, verdict):
    counts = mv_report.verdict_from_levels([p["level"] for p in problems] or ["PASS"])[1] \
        if problems else {"PASS": len([k for k in checks if checks[k] == "PASS"]),
                         "WARN": len([k for k in checks if checks[k] == "WARN"]),
                         "FAIL": len([k for k in checks if checks[k] == "FAIL"]),
                         "INFO": 0, "verdict": verdict}
    counts["verdict"] = verdict
    return {"checks": checks, "problems": problems, "classification": clas,
            "known_limits": KNOWN_LIMITS, "facts": facts, "counts": counts,
            "verdict": verdict, "run_start": run_start,
            "scope": {"content_root": facts.get("content_root"), "root": ANIM_ROOT}}


def _finish(payload, run_start, now_ts):
    # 计算 levels / 写入由 main 负责；这里仅返回结构化结果
    payload["levels"] = [payload["checks"][k] for k in REQUIRED]
    return payload


# ---------------- 报告 ----------------
def _text(payload):
    L = ["AnimationSampleAudit / asset-audit/v1",
         "VERDICT=%s" % payload["verdict"],
         "SCOPE=%s" % payload["scope"].get("root")]
    L.append("[checks]")
    for k, v in payload["checks"].items():
        L.append("  %s=%s" % (k, v))
    L.append("[problems]")
    L += ["  - [%s] %s (count=%d)" % (p["level"], p["detail"], p["count"]) for p in payload["problems"]] \
        or ["  - <无>"]
    L.append("[classification]")
    for cat, items in payload["classification"].items():
        L.append("  %s=%s" % (cat, items))
    L.append("[known_limits]")
    L += ["  - %s" % x for x in payload["known_limits"]]
    L.append("[facts]")
    L.append("  " + json.dumps(payload["facts"], ensure_ascii=False, default=str))
    return "\n".join(L) + "\n"


def _emit(payload, run_start):
    txt, js = P.report_paths(STEM)
    mv_log.write_report(STEM + ".txt", _text(payload))
    data = mv_report.write_report(
        txt[:-4] + ".json", payload, generator=GEN, verdict=payload["verdict"],
        counts=payload["counts"], run_complete=True, full_coverage=True,
        now=run_start, sources=[payload["scope"].get("content_root") or ""])
    return txt, txt[:-4] + ".json", data


# ---------------- --selftest ----------------
def _selftest(run_start, now_ts):
    def mk(tmp):
        cr = os.path.join(tmp, "Content")
        os.makedirs(os.path.join(cr, ANIM_ROOT, "Episodes", "02_intro_beta"), exist_ok=True)
        os.makedirs(os.path.join(cr, ANIM_ROOT, "Assets", "characters",
                                "ch_alpha_ue", "Rigs"), exist_ok=True)
        for ch in CHARACTERS:
            os.makedirs(os.path.join(cr, ANIM_ROOT, "Assets", "characters", ch, "Rigs"),
                        exist_ok=True)
        # 入口：总剪辑带上它引用的三镜，供 master_edit_shots_resolvable 解析
        shot_refs = tuple("/Game/%s/Episodes/02_intro_beta/02_010_%s_Seq"
                          % (ANIM_ROOT, n) for n in ("0005", "0010", "0020"))
        P.synthetic_uasset(os.path.join(cr, ENTRY_LEVEL), size=2048)
        P.synthetic_uasset(os.path.join(cr, ENTRY_SEQ), size=2048, ascii=shot_refs)
        # 角色 rig（全给）
        for ch in CHARACTERS:
            P.synthetic_uasset(os.path.join(cr, ANIM_ROOT, "Assets", "characters",
                                           ch, "Rigs", "%s_CtrlRig.uasset" % ch), size=2048)
        # 分镜
        for n in ("0005", "0010", "0020"):
            P.synthetic_uasset(os.path.join(cr, SHOT_DIR, "02_010_%s_Seq.uasset" % n), size=2048)
        # 散落资产若干
        for i in range(5):
            P.synthetic_uasset(os.path.join(cr, ANIM_ROOT, "Assets", "props", "P%d.uasset" % i),
                              size=2048)
        return cr

    cases = [
        ("根缺失", lambda t, cr: (_rmtree(os.path.join(cr, ANIM_ROOT)), {})[1],
         "sample_root_missing", None),
        ("入口缺失", lambda t, cr: (_rm(os.path.join(cr, ENTRY_LEVEL)), {})[1],
         "short_film_entry_invalid", None),
        ("缺一个 rig", lambda t, cr: (_rm(os.path.join(cr, ANIM_ROOT, "Assets", "characters",
                                                       "ch_gamma_ue", "Rigs", "ch_gamma_ue_CtrlRig.uasset")), {})[1],
         "character_rig_missing", None),
        ("包损坏", lambda t, cr: (P.synthetic_uasset(os.path.join(cr, ANIM_ROOT, "Assets", "props", "Bad.uasset"),
                                                     magic=b"\x00\x00\x00\x00"), {})[1],
         "package_integrity", None),
        ("分镜缺失", lambda t, cr: (_rm(os.path.join(cr, SHOT_DIR, "02_010_0010_Seq.uasset")), {})[1],
         "master_edit_shot_missing", None),
    ]
    n, passed = 0, 0
    # 正例
    with tempfile.TemporaryDirectory() as tmp:
        cr = mk(tmp)
        r = run_audit(cr, run_start, now_ts)
        n += 1
        ok = (all(v == "PASS" for v in r["checks"].values()) and not r["problems"]
              and r["verdict"] == "PASS")
        passed += 1 if ok else 0
        if not ok:
            sys.stderr.write("SELFTEST positive failed: %s\n" %
                             json.dumps(r["problems"], ensure_ascii=False, default=str))
    # 负例
    for name, fn, eid, extra in cases:
        with tempfile.TemporaryDirectory() as tmp:
            cr = mk(tmp)
            fn(tmp, cr)
            r = run_audit(cr, run_start, now_ts)
            ids = {d["id"] for d in r["problems"]}
            ok = (eid in ids and r["verdict"] == "FAIL" and (extra is None or extra(r)))
            n += 1
            passed += 1 if ok else 0
            if not ok:
                sys.stderr.write("SELFTEST case %s failed: ids=%s verdict=%s\n" %
                                 (name, sorted(ids), r["verdict"]))
    v = "PASS" if passed == n else "FAIL"
    print("SELFTEST=%d/%d" % (passed, n))
    print("VERDICT=" + v)
    return 0 if v == "PASS" else 1


def _rm(p):
    try:
        os.remove(p)
    except OSError:
        pass


def _rmtree(p):
    shutil_rm(p)


def shutil_rm(p):
    import shutil
    try:
        shutil.rmtree(p, ignore_errors=True)
    except Exception:
        pass


# ---------------- CLI ----------------
def main(argv=None):
    ap = argparse.ArgumentParser(prog="verify_animation_sample")
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--content-root")
    a, _ = ap.parse_known_args(argv)
    try:
        import time
        run_start = float(os.environ.get("MV_AUDIT_RUN_START") or time.time())
    except ValueError:
        run_start = time.time()
    if run_start > time.time() + 60:
        run_start = time.time()
    now_ts = run_start
    cr = os.path.abspath(a.content_root or P.content_root())

    if a.selftest:
        return _selftest(run_start, now_ts)
    r = run_audit(cr, run_start, now_ts)
    if a.report:
        txt, js, data = _emit(r, run_start)
        vp = mv_report.verify_report(js, require_checks=True, run_start=run_start)
        if vp:
            sys.stderr.write("envelope 自验未通过：%s\n" % vp)
        print("REPORT_TXT=%s" % txt)
        print("REPORT_JSON=%s" % js)
    if a.json:
        print(json.dumps(r, ensure_ascii=False, default=str, indent=2))
    else:
        print(_text(r).strip())
    print("VERDICT=%s" % r["verdict"])
    return {mv_report.VERDICT_PASS: 0, mv_report.VERDICT_FAIL: 1}.get(r["verdict"], 2)


if __name__ == "__main__":
    sys.exit(main())

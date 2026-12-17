# -*- coding: utf-8 -*-
"""MV 工作流管线 v2 —— 单一入口 + 单一事实源 + 阶段状态机。

设计文档: Scripts/Docs/Video/MV/WORKFLOW_V2_DESIGN.md
事实源: contract/outfit_map.json（char_mesh / audio_src / duration_sec / master_path）

阶段（逐歌顺序执行, 禁止并行）:
  S0    结构解析    workflow/s01_preprod/suno_parse.py（本机 Python, 退出码判定）
  S0.5  音频导入    pipelines/batch/import_new_songs_audio.py（报告 import_songs_report.txt 逐歌 OK + rc=0）
  S1S2  段落编排    pipelines/sections/mv_pipeline_sections_batch.py（报告 multi_song_sequence_build.txt 逐歌 rc=0）
  S3    内容填充    pipelines/sections/mv_pipeline_sections_fill_batch.py（报告 multi_song_fill.txt 逐歌 rc=0）
  S4    资产验收    qa/verify_multi_song_assets.py（报告 multi_song_asset_verify.txt TOTAL FAIL=0）
  S5    渲染出片    ue/render_mv.py（MV_SONG=<歌>; MP4 落 Saved/MV/Render）

状态机: Saved/MV/Log/state/<歌名>.state.json
  {"song":..., "updated":..., "stages":{"S0":"done|running|pending|failed:<原因>", ...}}
  每阶段开始写 running, 成功写 done, 失败写 failed:<摘要>。
  --resume 跳过 done 阶段从第一个非 done 继续。

退出码不可信（CoreRedirect 噪音固定 exit 1）: UE 阶段一律读报告文件判定,
commandlet 退出码仅记日志。

用法（Scripts/MV 下）:
  python pipelines/orchestration/mv_workflow_v2.py --songs 全部
  python pipelines/orchestration/mv_workflow_v2.py --songs 星海信笺 --resume
  python pipelines/orchestration/mv_workflow_v2.py --songs 星海信笺 --only S0,S4
  python pipelines/orchestration/mv_workflow_v2.py --report
  python pipelines/orchestration/mv_workflow_v2.py --songs 全部 --dry-run
  python pipelines/orchestration/mv_workflow_v2.py --selftest     # 纯逻辑单测, 不进 UE
"""
import argparse
import glob
import io
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
MV = os.path.dirname(os.path.dirname(HERE))   # Scripts/MV
PROJ = os.path.dirname(os.path.dirname(MV))     # 工程根
UE = os.path.normpath(os.path.join(
    PROJ, "..", "UE_5.8", "Engine", "Binaries", "Win64", "UnrealEditor-Cmd.exe"))
UPROJECT = os.path.join(PROJ, "VirtualStudio.uproject")
OUTFIT_MAP = os.path.join(MV, "contract", "outfit_map.json")
EXAMPLES = os.path.join(MV, "workflow", "s01_preprod", "examples")
SUNO_PARSE = os.path.join(MV, "workflow", "s01_preprod", "suno_parse.py")
RENDER_CONFIG = os.path.join(MV, "workflow", "s11_render", "render_config.py")
RENDER_ROOT = os.path.join(PROJ, "Saved", "MV", "Render")
import mv_log
LOG_ROOT = mv_log.log_root()
STATE_DIR = os.path.join(LOG_ROOT, "state")
LOGDIR = mv_log.log_dir(stage="misc")
os.makedirs(LOGDIR, exist_ok=True)
os.makedirs(STATE_DIR, exist_ok=True)

STAGES = ("S0", "S0.5", "S1S2", "S3", "S4", "S5")
STAGE_LABELS = {
    "S0": "结构解析",
    "S0.5": "音频导入",
    "S1S2": "段落编排",
    "S3": "内容填充",
    "S4": "资产验收",
    "S5": "渲染出片",
}
DONE = "done"
PENDING = "pending"
RUNNING = "running"


# ============ 状态机（纯逻辑, 可单测） ============

def new_state(song):
    return {"song": song, "updated": "", "sections_sha256": None,
            "stages": {s: PENDING for s in STAGES}}


def sections_fingerprint(song):
    """sections.json 内容指纹 (sha256); 文件不存在返回 None。

    用于 --resume 前提校验: 指纹不符说明分镜已改, done 的下游阶段不可信。
    """
    import hashlib
    path = os.path.join(EXAMPLES, "%s.json" % song)
    if not os.path.isfile(path):
        return None
    try:
        with open(path, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()
    except OSError:
        return None


def _state_path(state_dir, song):
    return os.path.join(state_dir, "%s.state.json" % song)


def load_state(state_dir, song):
    """读状态文件; 不存在或缺阶段键则补默认 pending。"""
    st = new_state(song)
    path = _state_path(state_dir, song)
    if os.path.isfile(path):
        try:
            with io.open(path, encoding="utf-8") as f:
                data = json.load(f)
            for k in STAGES:
                st["stages"][k] = data.get("stages", {}).get(k, PENDING) or PENDING
            st["sections_sha256"] = data.get("sections_sha256")
        except (ValueError, OSError):
            pass  # 损坏的状态文件按全新处理
    return st


def save_state(state_dir, state):
    state["updated"] = time.strftime("%Y-%m-%d %H:%M:%S")
    path = _state_path(state_dir, state["song"])
    with io.open(path, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=1)
    return path


def set_stage(state, stage, value):
    state["stages"][stage] = value


def stages_to_run(state, resume=False, only=None):
    """resume: 跳过 done; only: 只跑指定阶段（仍受 resume 跳过规则约束）。"""
    want = [s for s in STAGES if (only is None or s in only)]
    if resume:
        want = [s for s in want if not state["stages"].get(s, PENDING).startswith(DONE)]
    return want


# ============ 报告解析（纯逻辑, 可单测） ============

def parse_rc_report(text, songs):
    """批处理报告（multi_song_sequence_build / multi_song_fill）:
    逐歌行形如 '歌名     rc=0    12.3s ...'; 目标歌必须全部 rc=0。
    返回 {song: True/False}。"""
    out = {}
    lines = text.splitlines()
    for song in songs:
        line = next((l for l in lines if l.startswith(song)), "")
        m = re.search(r"rc=(-?\d+)", line)
        out[song] = bool(m) and m.group(1) == "0"
    return out


def parse_import_report(text, songs):
    """import_songs_report.txt: 逐歌 '<歌>  OK/FAIL/SKIP ...' + 末尾 'rc=N' 汇总行。
    成功 = 该歌行为 OK 或 SKIP 且汇总 rc=0 同时满足（缺 rc=0 汇总行 = 报告未
    写完, 可能进程中断, 判失败; FAIL 行判失败）。
    返回 {song: True/False}。"""
    lines = text.splitlines()
    rc_ok = any(l.strip() == "rc=0" for l in lines)
    out = {}
    for song in songs:
        line = next((l for l in lines if l.startswith(song)), "")
        out[song] = rc_ok and re.search(
            r"^%s\s+(?:OK|SKIP)\b" % re.escape(song), line) is not None
    return out


def parse_verify_report(text):
    """multi_song_asset_verify.txt 尾部 'TOTAL OK=n FAIL=m'; FAIL=0 即通过。"""
    lines = [l for l in text.splitlines() if l.strip().startswith("TOTAL ")]
    if not lines:
        return False
    m = re.search(r"FAIL=(\d+)", lines[-1])
    return bool(m) and m.group(1) == "0"


def resolve_master_path(song, outfit_entry, render_config_text):
    """S5 Master 路径: outfit_map 的 master_path 优先, 否则从 render_config.py
    的 SONG_MASTER 反查（正则, 不 import——render_config 依赖 unreal 侧 mv_paths）。"""
    mp = (outfit_entry or {}).get("master_path")
    if mp:
        return mp
    if render_config_text:
        m = re.search(r'"%s"\s*:\s*"([^"]+)"' % re.escape(song), render_config_text)
        if m:
            return m.group(1)
    return None


def stage_all_ok(stage, report_text, songs):
    """给定阶段 + 报告全文, 判定目标歌是否全部通过。"""
    if stage == "S0.5":
        return all(parse_import_report(report_text, songs).values())
    if stage in ("S1S2", "S3"):
        return all(parse_rc_report(report_text, songs).values())
    if stage == "S4":
        return parse_verify_report(report_text)
    return False


# ============ 执行 ============

def _latest_report(pattern):
    """跨日期目录找最新的匹配报告（子脚本自带日期目录）。"""
    cands = glob.glob(os.path.join(LOG_ROOT, "*", pattern))
    return max(cands, key=os.path.getmtime) if cands else ""


def _read_text(path):
    if path and os.path.isfile(path):
        with io.open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    return ""


MUSIC_CONTENT_DIR = os.path.join(PROJ, "Content", "MV", "Music")


def music_asset_path(song, content_dir=MUSIC_CONTENT_DIR):
    """S0.5 幂等预检查用: /Game/MV/Music/<歌>音频 对应的磁盘 uasset 路径。"""
    return os.path.join(content_dir, "%s音频.uasset" % song)


def music_asset_exists(song, content_dir=MUSIC_CONTENT_DIR):
    """资产已导入 = 磁盘上存在 <歌>音频.uasset（无需编辑器即可判定）。"""
    return os.path.isfile(music_asset_path(song, content_dir))


def run_cmd(cmd, log_path, env_extra=None, cwd=None):
    """跑子进程, stdout/stderr 落日志, 返回退出码（仅记日志, 不作判定）。"""
    env = dict(os.environ)
    env.update(env_extra or {})
    print("    $ %s" % " ".join(cmd[:3]), "->", os.path.basename(log_path))
    with open(log_path, "w", encoding="utf-8") as logf:
        return subprocess.call(cmd, stdout=logf, stderr=subprocess.STDOUT,
                               env=env, cwd=cwd)


def run_ue_stage(stage, script_rel, songs, min_gb):
    """跑一个 UE commandlet 阶段; 成败由报告文件判定, 返回 (ok, detail)。"""
    script = os.path.join(MV, script_rel)
    log_path = os.path.join(LOGDIR, "workflow_v2_%s.log" % stage.replace(".", "_"))
    env = {"MV_SONGS": ",".join(songs), "MV_MIN_COMMIT_GB": str(min_gb)}
    rc = run_cmd([UE, UPROJECT, "-run=pythonscript", "-script=" + script,
                  "-unattended", "-nopause", "-nullrhi", "-stdout"],
                 log_path, env)
    print("    commandlet exit=%s (仅记日志, 判定以报告为准)" % rc)

    report_map = {
        "S0.5": "import_songs_report.txt",
        "S1S2": "multi_song_sequence_build.txt",
        "S3": "multi_song_fill.txt",
        "S4": "multi_song_asset_verify.txt",
    }
    rep = _latest_report(report_map[stage])
    if not rep:
        return False, "报告不存在: %s" % report_map[stage]
    text = _read_text(rep)
    if stage_all_ok(stage, text, songs):
        return True, os.path.relpath(rep, LOG_ROOT)
    return False, "报告未全通过: %s" % os.path.relpath(rep, LOG_ROOT)


def run_s0(song):
    """S0 结构解析: sections.json 存在且比 lyrics 新则幂等跳过, 否则 suno_parse --check。"""
    lyrics = os.path.join(EXAMPLES, song + ".lyrics")
    js = os.path.join(EXAMPLES, song + ".json")
    if not os.path.isfile(lyrics):
        return False, "缺少歌词文件: %s" % lyrics
    if os.path.isfile(js) and os.path.getmtime(js) > os.path.getmtime(lyrics):
        return True, "sections.json 已最新（幂等跳过）"
    try:
        with io.open(OUTFIT_MAP, encoding="utf-8") as f:
            dur = json.load(f).get(song, {}).get("duration_sec")
    except (OSError, ValueError) as e:
        return False, "outfit_map 读取失败: %s" % e
    if not dur:
        return False, "outfit_map 缺 duration_sec 且无现成 sections.json"
    log_path = os.path.join(LOGDIR, "workflow_v2_S0.log")
    rc = run_cmd([sys.executable, SUNO_PARSE, lyrics, "--song", song,
                  "--duration", str(dur), "--check", "--out", js], log_path)
    if rc != 0:
        return False, "suno_parse 退出码 %d" % rc
    return True, "sections.json 已生成"


def run_s5(song, outfit_entry, approved):
    """S5 渲染: master_path 校验 -> require-approve -> render_mv.py -> MP4 存在。"""
    with io.open(RENDER_CONFIG, encoding="utf-8") as f:
        rc_text = f.read()
    master = resolve_master_path(song, outfit_entry, rc_text)
    if not master:
        return False, "无 master_path（outfit_map 与 SONG_MASTER 均未登记）"
    mp4s = glob.glob(os.path.join(RENDER_ROOT, "**", "*.mp4"), recursive=True)
    hit = [p for p in mp4s if song in os.path.basename(os.path.dirname(p)) or
           song in os.path.basename(p)]
    if hit:
        return True, "成片已存在（幂等跳过）: %s" % hit[0]
    if not approved:
        return False, "需人工确认(--yes)后才提交渲染: master=%s" % master
    script = os.path.join(MV, "ue", "render_mv.py")
    log_path = os.path.join(LOGDIR, "workflow_v2_S5.log")
    rc = run_cmd([UE, UPROJECT, "-run=pythonscript", "-script=" + script,
                  "-unattended", "-nopause", "-nullrhi", "-stdout"],
                 log_path, {"MV_SONG": song})
    print("    commandlet exit=%s (仅记日志)" % rc)
    hit = [p for p in glob.glob(os.path.join(RENDER_ROOT, "**", "*.mp4"), recursive=True)
           if song in p]
    if hit:
        return True, "MP4: %s" % hit[0]
    return False, "渲染后未找到 MP4（Saved/MV/Render）"


def run_song(song, outfit_entry, opts):
    """对单曲按 STAGES 顺序执行, 返回是否全部通过。"""
    state = load_state(STATE_DIR, song)
    # sections 指纹校验: 分镜变更后, 下游 done 阶段降级 pending, 防止 --resume 假续跑
    current_fp = sections_fingerprint(song)
    if state.get("sections_sha256") != current_fp:
        if state.get("sections_sha256") is not None:
            for stage in ("S1S2", "S3", "S4", "S5"):
                if state["stages"].get(stage, PENDING).startswith(DONE):
                    state["stages"][stage] = PENDING
                    print("  [FP] sections.json 已变更, %s 降级 pending" % stage)
        state["sections_sha256"] = current_fp
    todo = stages_to_run(state, resume=opts.resume, only=opts.only)
    print("== %s == 计划阶段: %s" % (song, ",".join(todo) or "(无)"))
    if not todo:
        return True
    for stage in todo:
        set_stage(state, stage, RUNNING)
        save_state(STATE_DIR, state)
        print("  [%s] %s ..." % (stage, STAGE_LABELS[stage]))
        if stage == "S0":
            ok, detail = run_s0(song)
        elif stage == "S0.5" and music_asset_exists(song):
            ok, detail = True, "音频资产已存在（幂等跳过）: %s" % music_asset_path(song)
        elif stage == "S5":
            ok, detail = run_s5(song, outfit_entry, approved=opts.yes)
        else:
            script_map = {
                "S0.5": os.path.join("pipelines", "batch", "import_new_songs_audio.py"),
                "S1S2": os.path.join("pipelines", "sections", "mv_pipeline_sections_batch.py"),
                "S3": os.path.join("pipelines", "sections", "mv_pipeline_sections_fill_batch.py"),
                "S4": os.path.join("qa", "verify_multi_song_assets.py"),
            }
            ok, detail = run_ue_stage(stage, script_map[stage], [song], opts.min_commit_gb)
        set_stage(state, stage, DONE if ok else "failed:%s" % detail[:120])
        save_state(STATE_DIR, state)
        print("    [%s] %s (%s)" % ("OK" if ok else "FAIL", STAGE_LABELS[stage], detail))
        if not ok:
            print("  阶段失败, 中止 %s（--resume 可断点续跑）" % song)
            return False
    return True


# ============ 汇总表 / 入口 ============

def print_report(songs):
    print("歌名          " + "  ".join("%-6s" % s for s in STAGES))
    for song in songs:
        st = load_state(STATE_DIR, song)
        cells = []
        for s in STAGES:
            v = st["stages"].get(s, PENDING)
            if v.startswith("failed:"):
                v = "FAIL"
            elif v == DONE:
                v = "done"
            cells.append("%-6s" % v)
        print("%-12s %s" % (song, "  ".join(cells)))
    print("状态目录: %s" % STATE_DIR)


def _selftest():
    """纯逻辑单测: 状态机读写 + 三类报告解析 + 阶段过滤 + master 反查。不依赖 unreal。"""
    import tempfile
    ok = [0]

    def chk(cond, label):
        print("  [%s] %s" % ("OK" if cond else "FAIL", label))
        if cond:
            ok[0] += 1

    # ---- 状态机读写 ----
    with tempfile.TemporaryDirectory() as td:
        st = load_state(td, "星海信笺")
        chk(st["stages"] == {s: PENDING for s in STAGES}, "新状态默认全 pending")
        set_stage(st, "S0", DONE)
        set_stage(st, "S3", "failed:报告未全通过: xxx")
        save_state(td, st)
        st2 = load_state(td, "星海信笺")
        chk(st2["stages"]["S0"] == DONE, "save/load 往返保留 done")
        chk(st2["stages"]["S3"].startswith("failed:"), "save/load 往返保留 failed 原因")
        chk(load_state(td, "不存在的歌")["stages"]["S5"] == PENDING, "缺文件按全 pending")
        chk(stages_to_run(st2, resume=True) == ["S0.5", "S1S2", "S3", "S4", "S5"],
            "resume 跳过 done, failed(S3) 重跑")
        chk(stages_to_run(st2, resume=False, only={"S0", "S4"}) == ["S0", "S4"],
            "--only S0,S4 过滤")
        chk(stages_to_run(st2, resume=True, only={"S0"}) == [], "resume + only 全 done 则空")

    # ---- rc 报告（S1S2 / S3）----
    txt = "星海信笺  rc=0    12.3s mesh=/Game/x\n" \
          "晴空便利店 rc=-1   3.1s mesh=/Game/y\n" \
          "机械之心  rc=0    9.9s mesh=/Game/z\n"
    r = parse_rc_report(txt, ["星海信笺", "晴空便利店", "机械之心"])
    chk(r == {"星海信笺": True, "晴空便利店": False, "机械之心": True}, "rc 报告逐歌判定")
    chk(not stage_all_ok("S1S2", txt, ["星海信笺", "晴空便利店"]), "rc 报告任一失败即 False")

    # ---- import 报告（S0.5）----
    imp = "音频导入  2026-11-24\n" + "=" * 60 + "\n" \
          "星海信笺  OK 已存在,跳过\n" \
          "机械之心  FAIL 源文件不存在: D:/x.wav\n" \
          "霓裳羽衣  SKIP 无 audio_src\n" + "=" * 60 + "\nrc=1\n"
    r = parse_import_report(imp, ["星海信笺", "机械之心", "霓裳羽衣"])
    chk(r["星海信笺"] is False, "import 报告 rc=1 时逐歌全判失败")
    chk(r["机械之心"] is False, "import FAIL 判失败")
    imp_ok = imp.replace("机械之心  FAIL 源文件不存在: D:/x.wav", "机械之心  OK") \
                .replace("rc=1", "rc=0")
    r = parse_import_report(imp_ok, ["星海信笺", "机械之心", "霓裳羽衣"])
    chk(all(r.values()), "import 报告全 OK + SKIP + rc=0 判通过（SKIP 不判失败）")
    imp_no_rc = imp_ok.replace("=" * 60 + "\nrc=0", "")
    chk(not parse_import_report(imp_no_rc, ["星海信笺"])["星海信笺"],
        "import 报告缺 rc=0 汇总行判失败")
    imp_fail = imp_ok.replace("机械之心  OK", "机械之心  FAIL x")
    chk(not parse_import_report(imp_fail, ["机械之心"])["机械之心"],
        "import 报告含 FAIL 判失败")

    # ---- S0.5 幂等预检查（磁盘资产路径）----
    fake_dir = os.path.join(tempfile.mkdtemp(), "MV", "Music")
    os.makedirs(fake_dir, exist_ok=True)
    chk(not music_asset_exists("星海信笺", fake_dir), "预检查: 无 uasset 判不存在")
    open(os.path.join(fake_dir, "星海信笺音频.uasset"), "wb").close()
    chk(music_asset_exists("星海信笺", fake_dir), "预检查: uasset 存在即跳过导入")
    chk(music_asset_path("星海信笺", fake_dir).replace("\\", "/").endswith("Music/星海信笺音频.uasset"),
        "预检查: 路径 = Content/MV/Music/<歌>音频.uasset")

    # ---- verify 报告（S4）----
    chk(stage_all_ok("S4", "a\nb\nTOTAL OK=38 FAIL=0", ["x"]), "verify TOTAL FAIL=0")
    chk(not stage_all_ok("S4", "a\nTOTAL OK=36 FAIL=2", ["x"]), "verify FAIL!=0 判失败")
    chk(not stage_all_ok("S4", "无 TOTAL 行", ["x"]), "verify 缺 TOTAL 判失败")

    # ---- master_path 反查 ----
    rc_text = 'SONG_MASTER = {\n    "彩虹节拍": "/Game/MV/Sequences/彩虹节拍/MV_Master_Fritia.MV_Master_Fritia",\n}\n'
    chk(resolve_master_path("彩虹节拍", {}, rc_text) ==
        "/Game/MV/Sequences/彩虹节拍/MV_Master_Fritia.MV_Master_Fritia",
        "master_path 从 SONG_MASTER 反查")
    chk(resolve_master_path("彩虹节拍", {"master_path": "/Game/A"}, rc_text) == "/Game/A",
        "outfit_map master_path 优先于 SONG_MASTER")
    chk(resolve_master_path("未知歌", {}, rc_text) is None, "两处都没有返回 None")

    print("selftest: %d checks passed" % ok[0])
    return ok[0] > 0


def main():
    ap = argparse.ArgumentParser(description="MV 工作流 v2 编排器（阶段状态机 + 报告判定）")
    ap.add_argument("--songs", default="全部", help="逗号分隔歌名, 或 '全部'（outfit_map 所有歌）")
    ap.add_argument("--resume", action="store_true", help="断点续跑: 跳过 done 阶段")
    ap.add_argument("--only", default="", help="只跑指定阶段, 如 S0,S4")
    ap.add_argument("--report", action="store_true", help="打印全部歌的阶段状态汇总表（不执行）")
    ap.add_argument("--dry-run", action="store_true", help="只打印计划不执行")
    ap.add_argument("--yes", action="store_true", help="S5 渲染免确认（默认 require-approve）")
    ap.add_argument("--min-commit-gb", type=float, default=0.5)
    ap.add_argument("--selftest", action="store_true", help="纯逻辑单测（不依赖 unreal）")
    ns = ap.parse_args()

    if ns.selftest:
        return 0 if _selftest() else 1

    with io.open(OUTFIT_MAP, encoding="utf-8") as f:
        outfit = json.load(f)
    songs = sorted(outfit) if ns.songs == "全部" else ns.songs.split(",")
    ns.only = {s.strip() for s in ns.only.split(",") if s.strip()} or None
    bad = (ns.only or set()) - set(STAGES)
    if bad:
        print("未知阶段: %s (已知: %s)" % (",".join(sorted(bad)), ",".join(STAGES)))
        return 2

    if ns.report:
        print_report(songs)
        return 0

    print("计划: %s" % " -> ".join(songs))
    print("状态: %s | 日志: %s" % (STATE_DIR, LOGDIR))
    if ns.dry_run:
        for song in songs:
            todo = stages_to_run(load_state(STATE_DIR, song),
                                 resume=ns.resume, only=ns.only)
            print("  %s: %s" % (song, " -> ".join(todo) or "(无)"))
        print("DRY-RUN: 未执行任何阶段")
        return 0

    failed = []
    for song in songs:  # 逐歌逐阶段串行, 禁止并行
        if not run_song(song, outfit.get(song, {}), ns):
            failed.append(song)
    if failed:
        print("FAILED: %s" % ", ".join(failed))
        return 1
    print("ALL OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())

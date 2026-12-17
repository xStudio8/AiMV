# -*- coding: utf-8 -*-
"""单曲全流程顺序编排器（S0→S4 一条命令）。

前置: contract/outfit_map.json 中该歌条目已有 audio_src 与 char_mesh，
      且 workflow/s01_preprod/examples/<歌名>.lyrics 已写好（Suno 时间戳格式）。

用法（可多歌，逗号分隔）:
  python pipelines/orchestration/mv_song_workflow.py --songs 星海信笺,晴空便利店
  python pipelines/orchestration/mv_song_workflow.py --songs 霓裳羽衣 --dry-run   # 只打计划
  python pipelines/orchestration/mv_song_workflow.py --songs 全部                 # outfit_map 内所有歌

阶段:
  S0    suno_parse 歌词 -> sections.json --check（本机 Python）
  S0.5  音频导入 UE -> /Game/MV/Music/<歌名>音频（commandlet）
  S1+S2 Master + SEC_* 段落编排（commandlet）
  S3    相机/灯光按拍点填充（commandlet）
  S4    资产正确性验收（commandlet，FAIL!=0 即退出非零）
日志: <项目>/Saved/MV/Log/<日期>/workflow_<歌名>.log
"""
import argparse
import io
import json
import os
import subprocess
import sys
import time

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
MV = os.path.dirname(os.path.dirname(SCRIPT_DIR))  # Scripts/MV
PROJ = os.path.dirname(os.path.dirname(MV))  # 工程根
UE = os.path.join(PROJ, "..", "UE_5.8", "Engine", "Binaries", "Win64",
                  "UnrealEditor-Cmd.exe")
UE = os.path.normpath(UE)
UPROJECT = os.path.join(PROJ, "VirtualStudio.uproject")
EXAMPLES = os.path.join(MV, "workflow", "s01_preprod", "examples")
import sys
if MV not in sys.path:
    sys.path.insert(0, MV)
import mv_log
LOGDIR = mv_log.log_dir(stage="s01_preprod")

STAGE_CMDS = [
    ("S0.5 音频导入", "pipelines/batch/import_new_songs_audio.py"),
    ("S1+S2 段落编排", "pipelines/sections/mv_pipeline_sections_batch.py"),
    ("S3 内容填充", "pipelines/sections/mv_pipeline_sections_fill_batch.py"),
    ("S4 资产验收", os.path.join("qa", "verify_multi_song_assets.py")),
]


def run_ue_stage(label, script, songs, min_gb):
    """跑一个 UE commandlet 阶段, 返回 (ok, log_path)。

    命令退出码不可靠（Saved/Config 下 CoreRedirect 冲突会固定导致 exit 1），
    因此按各阶段的报告文件判定真实成败:
      导入  -> 日志里 [ImportSongs] DONE rc=0
      编排  -> multi_song_sequence_build.txt 每首歌 rc=0
      填充  -> multi_song_fill.txt 每首歌 rc=0
      验收  -> multi_song_asset_verify.txt 的 TOTAL ... FAIL=0
    """
    log_path = os.path.join(LOGDIR, "workflow_%s.log" % label[:4])
    env = dict(os.environ, MV_SONGS=",".join(songs), MV_MIN_COMMIT_GB=str(min_gb))
    cmd = [UE, UPROJECT, "-run=pythonscript", "-script=" + os.path.join(MV, script),
           "-unattended", "-nopause", "-nullrhi", "-stdout"]
    with open(log_path, "w", encoding="utf-8") as logf:
        rc = subprocess.call(cmd, stdout=logf, stderr=subprocess.STDOUT, env=env)
    if not os.path.exists(log_path):
        return False, log_path
    with io.open(log_path, encoding="utf-8", errors="replace") as f:
        text = f.read()
    today = os.path.basename(LOGDIR)
    if label.startswith("S0.5"):
        rep = os.path.join(LOGDIR, "import_songs_report.txt")
        if not os.path.exists(rep):
            return False, log_path
        with io.open(rep, encoding="utf-8", errors="replace") as f:
            text = f.read()
        # 报告格式: 逐歌 "OK/FAIL/SKIP" 行 + 末尾 "rc=0" 汇总行
        return "rc=0" in text.split("=" * 60)[-1], log_path
    if label.startswith("S1"):
        rep = os.path.join(LOGDIR, "multi_song_sequence_build.txt")
        return os.path.exists(rep) and _report_all_ok(rep, songs), log_path
    if label.startswith("S3"):
        rep = os.path.join(LOGDIR, "multi_song_fill.txt")
        return os.path.exists(rep) and _report_all_ok(rep, songs), log_path
    if label.startswith("S4"):
        rep = os.path.join(LOGDIR, "multi_song_asset_verify.txt")
        if not os.path.exists(rep):
            return False, log_path
        with io.open(rep, encoding="utf-8", errors="replace") as f:
            tail = f.read()[-200:]
        return "FAIL=0" in tail, log_path
    return rc == 0, log_path


def _report_all_ok(report_path, songs):
    """批处理报告里目标歌曲必须全部 rc=0"""
    with io.open(report_path, encoding="utf-8", errors="replace") as f:
        lines = f.readlines()
    ok = True
    for song in songs:
        line = next((l for l in lines if l.startswith(song)), "")
        if "rc=0" not in line:
            ok = False
    return ok


def run_song(song, min_gb):
    """对单曲顺序执行 S0→S4, 返回是否全部通过"""
    print("== %s ==" % song)
    lyrics = os.path.join(EXAMPLES, song + ".lyrics")
    js = os.path.join(EXAMPLES, song + ".json")
    if not os.path.exists(lyrics):
        print("  [FAIL] 缺少歌词文件: %s" % lyrics)
        return False

    # S0: Suno 解析 + 校验（本机, 无需 UE）
    dur = json.load(io.open(os.path.join(MV, "contract", "outfit_map.json"),
                            encoding="utf-8"))[song].get("duration_sec")
    if not os.path.exists(js) or os.path.getmtime(lyrics) > os.path.getmtime(js):
        if not dur:
            print("  [FAIL] outfit_map 缺 duration_sec（音频时长秒）且无现成 sections.json")
            return False
        r = subprocess.call([sys.executable, os.path.join(EXAMPLES, "..", "suno_parse.py"),
                             lyrics, "--song", song, "--duration", str(dur),
                             "--check", "--out", js])
        if r != 0:
            print("  [FAIL] S0 suno_parse")
            return False
    print("  [OK] S0 sections.json")

    # UE 阶段逐个顺序执行
    ok_all = True
    for label, script in STAGE_CMDS:
        ok, log_path = run_ue_stage(label, script, [song], min_gb)
        print("  [%s] %s (%s)" % ("OK" if ok else "FAIL", label, log_path))
        if not ok and label.startswith("S4"):
            ok_all = False
        elif not ok:
            # 各阶段自带幂等重试（已存在跳过），失败继续跑后续会连锁失败，直接停
            print("  阶段失败，中止 %s" % song)
            return False
    return ok_all


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--songs", required=True, help="逗号分隔歌名, 或 '全部'")
    ap.add_argument("--min-commit-gb", type=float, default=0.5)
    ap.add_argument("--dry-run", action="store_true", help="只打印计划不执行")
    ns = ap.parse_args()

    with io.open(os.path.join(MV, "contract", "outfit_map.json"), encoding="utf-8") as f:
        outfit = json.load(f)
    songs = sorted(outfit) if ns.songs == "全部" else ns.songs.split(",")
    print("计划: %s" % " -> ".join(songs))
    if ns.dry_run:
        return 0

    failed = [s for s in songs if not run_song(s, ns.min_commit_gb)]
    if failed:
        print("FAILED: %s" % ", ".join(failed))
        return 1
    print("ALL OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())

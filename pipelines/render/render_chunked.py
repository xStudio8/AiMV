# -*- coding: utf-8 -*-
"""分块全片渲染编排器。

背景：全序列模式（无帧范围）下 MRQ 原生崩溃（EXCEPTION_ACCESS_VIOLATION 0x540，
MovieRenderPipelineCore），而帧范围模式（MV_START_FRAME/MV_END_FRAME）稳定通过。
本编排器把全片按块走已验证的范围路径逐块渲染，再用 ffmpeg concat 合并为全片 mp4。

用法（env 可覆盖）：
  RS_SEQ      /Game 序列路径（默认 rainbow 主序列）
  RS_TOTAL    总帧数（默认 6425，帧号 0..6424）
  RS_CHUNK    每块帧数（默认 500）
  RS_OUT      输出根（默认 Saved/MV/Render/<今天日期>）
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(HERE))))  # 工程根
MV_SCRIPTS = os.path.join(ROOT, "Scripts", "MV")
if MV_SCRIPTS not in sys.path:
    sys.path.insert(0, MV_SCRIPTS)

import mv_log
from contract.paths import PROJECT, stage_map_for

SEQ = os.environ.get("RS_SEQ") or "/Game/MV/Sequences/rainbow/MV_Master_SourMiku_Dance_0060-5516"
# 渲染地图 = 装配关卡（与编辑器里验证/调整的是同一份关卡+序列）
MAP = os.environ.get("MV_MAP") or stage_map_for("rainbow").rsplit("/", 1)[-1]
TOTAL = int(os.environ.get("RS_TOTAL") or "6425")
CHUNK = int(os.environ.get("RS_CHUNK") or "250")
TODAY = mv_log.log_dir(create=False)
OUT_ROOT = os.environ.get("RS_OUT") or os.path.join(
    PROJECT, "Saved", "MV", "Render", os.path.basename(TODAY))
BAT = os.path.join(MV_SCRIPTS, "workflow", "s11_render", "launchers", "render_mv.bat")
SEQNAME = os.path.basename(SEQ)
FFMPEG = os.path.join(PROJECT, "Plugins", "ue5-mmd-toolkit", "Tools", "ffmpeg", "ffmpeg.exe")


def chunks():
    start = 0
    while start < TOTAL:
        end = min(start + CHUNK, TOTAL) - 1
        # MV_END_FRAME 为排他语义（渲染 a..end-1），故传 end+1 才能含末帧
        yield start, end + 1
        start = end + 1


def main():
    report = mv_log.report_path("render_chunked_result.txt")
    lines = ["chunked render %s total=%d chunk=%d" % (SEQNAME, TOTAL, CHUNK), "=" * 60]
    mp4s = []
    for i, (a, b) in enumerate(chunks()):
        cdir = os.path.join(OUT_ROOT, "chunks", "c%02d_f%d" % (i, a))
        mp4 = os.path.join(cdir, "%s.mp4" % SEQNAME)
        if os.path.isfile(mp4):  # 幂等：已完成块跳过
            mp4s.append(mp4)
            lines.append("c%02d [%d-%d] SKIP 已存在" % (i, a, b))
            continue
        env = dict(os.environ, MV_START_FRAME=str(a), MV_END_FRAME=str(b), MV_MAP=MAP,
                   UE_EXTRA=os.environ.get("UE_EXTRA") or "-sm5")
        cmd = [BAT, SEQ, "720", cdir]
        rc = None
        for attempt in (1, 2):  # MRQ 长跑偶发崩溃：失败重试一次
            lines.append("c%02d [%d-%d] 渲染中(第%d次)..." % (i, a, b, attempt))
            print(lines[-1], flush=True)
            proc = subprocess.run(cmd, env=env, cwd=ROOT,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  errors="replace")
            rc = proc.returncode
            if rc == 0 and os.path.isfile(mp4):
                break
        if rc != 0 or not os.path.isfile(mp4):
            tail = (proc.stdout or "")[-1500:]
            lines.append("c%02d FAIL rc=%d\n%s" % (i, rc, tail))
            with open(report, "w", encoding="utf-8") as f:
                f.write("\n".join(lines))
            print("FAIL c%02d rc=%d" % (i, rc), flush=True)
            return 1
        mp4s.append(mp4)
        lines.append("c%02d [%d-%d] OK" % (i, a, b))
        print(lines[-1], flush=True)

    # concat 合并
    final = os.path.join(OUT_ROOT, "%s.mp4" % SEQNAME)
    lst = os.path.join(OUT_ROOT, "chunks", "concat.txt")
    os.makedirs(os.path.dirname(lst), exist_ok=True)
    with open(lst, "w", encoding="utf-8") as f:
        for m in mp4s:
            f.write("file '%s'\n" % m.replace("\\", "/"))
    cmd = [FFMPEG, "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", final]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, errors="replace")
    ok = proc.returncode == 0 and os.path.isfile(final)
    lines.append("concat rc=%d -> %s" % (proc.returncode, final))
    lines.append("VERDICT=%s" % ("PASS" if ok else "FAIL"))
    with open(report, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(lines[-2], flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

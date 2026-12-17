# -*- coding: utf-8 -*-
r"""全量正式渲染：8 段全帧 PNG（1280×720 CYCLES，分批长跑）。

对应 render_mv.py 的 MRQ 分批理念：每段全帧渲（3980 帧+预演扩展），
subprocess 段隔离（OOM 坑），断点续渲（已存在帧文件跳过——幂等续跑，
GASP 批量重定向同款策略）。预计 8+ 小时长跑，可多次续跑。
用法（blender 内单段）：--python render_full.py -- --shot <i>
主循环（系统 python）：python render_full.py
"""
import json
import os
import subprocess
import sys

try:
    _MV_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if _MV_ROOT not in sys.path:
        sys.path.insert(0, _MV_ROOT)
    from contract.paths import BLENDER_CMD as _BLENDER_CMD
except Exception:
    _BLENDER_CMD = os.environ.get("MV_BLENDER", "")
BLENDER = os.environ.get("MV_BLENDER") or _BLENDER_CMD

BD = r"D:\Assets\mv\pro\shots\shots_breakdown.json"
SHOTS = r"D:\Assets\mv\pro\shots"


def log(m):
    print("[RF] %s" % m, flush=True)


def render_full(shot):
    import bpy
    sid = shot["shot_id"]
    fp = os.path.join(SHOTS, sid, sid + ".blend")
    if not os.path.isfile(fp):
        log("%s FAIL 段工程不存在" % sid)
        return
    bpy.ops.wm.open_mainfile(filepath=fp)
    sc = bpy.context.scene
    f0, f1 = shot["frame_start"], shot["frame_end"]
    rdir = os.path.join(SHOTS, sid, "Render", "full")
    os.makedirs(rdir, exist_ok=True)
    cuts = sorted(shot["cuts"], key=lambda c: c["frame"])
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 64
    sc.render.resolution_x, sc.render.resolution_y = 1280, 720
    sc.render.image_settings.file_format = "PNG"
    done = skip = 0
    # P0-1：alen 未定义 NameError——补求值帧映射基准
    src_act = next((o.animation_data.action for o in sc.objects
                    if o.type == "ARMATURE" and o.animation_data
                    and o.animation_data.action), None)
    alen = int(src_act.frame_range[1] - src_act.frame_range[0]) or 114         if src_act else 114
    for fr in range(f0, f1):
        fpng = os.path.join(rdir, "f_%s_%04d.png" % (sid, fr))
        if os.path.isfile(fpng) and os.path.getsize(fpng) > 10000:
            skip += 1  # 断点续渲：已渲跳过
            continue
        cam = None
        for c in cuts:
            if c["frame"] <= fr:
                cam = sc.objects.get(c["camera"])
        if cam:
            sc.camera = cam
        eval_frame = ((fr - f0) % alen) + 1
        sc.frame_set(eval_frame)
        sc.render.filepath = fpng
        bpy.ops.render.render(write_still=True)
        done += 1
    log("%s rendered=%d skipped=%d total=%d"
        % (sid, done, skip, f1 - f0))


def main():
    if "--shot" in sys.argv:
        i = int(sys.argv[sys.argv.index("--shot") + 1])
        plan = json.load(open(BD, encoding="utf-8"))
        render_full(plan["shots"][i])
        return
    plan = json.load(open(BD, encoding="utf-8"))
    total = 0
    for i, shot in enumerate(plan["shots"]):
        r = subprocess.run([BLENDER, "-b", "-noaudio", "--factory-startup",
                            "--python", os.path.abspath(__file__),
                            "--", "--shot", str(i)],
                           capture_output=True, text=True)
        out = (r.stdout or "") + (r.stderr or "")
        for line in out.splitlines():
            if line.startswith("[RF]") and ("rendered=" in line
                                            or "FAIL" in line):
                print(line, flush=True)
                if "rendered=" in line:
                    import re
                    m = re.search(r"rendered=(\d+)", line)
                    if m:
                        total += int(m.group(1))
    log("SUMMARY new_frames=%d (全量长跑完成)" % total)
    try:
        import mv_log
        mv_log.write_text("render_full_summary.txt", "new_frames=%d" % total,
                          stage="s11_render")
    except Exception:
        pass


main()

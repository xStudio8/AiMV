# -*- coding: utf-8 -*-
r"""逐段正式渲染：8 段各抽 8 帧 PNG（1280×720 CYCLES）。

抽帧策略：段范围均匀 8 帧（含首尾）。坑位全套：subprocess 段隔离
（OOM）；模块级函数内 import bpy；CYCLES（EEVEE 大场景崩）；
filepath 无 # 自拼帧名；.bak 渲前不备份（渲染只读段工程）。
用法（blender 内单段）：--python render_shots.py -- --shot <i>
主循环（系统 python）：python render_shots.py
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
N_FRAMES = 8


def log(m):
    print("[RD] %s" % m, flush=True)


def render_shot(shot):
    import bpy
    sid = shot["shot_id"]
    fp = os.path.join(SHOTS, sid, sid + ".blend")
    if not os.path.isfile(fp):
        log("%s FAIL 段工程不存在" % sid)
        return None
    bpy.ops.wm.open_mainfile(filepath=fp)
    sc = bpy.context.scene
    f0, f1 = shot["frame_start"], shot["frame_end"]
    rdir = os.path.join(SHOTS, sid, "Render", "final")
    os.makedirs(rdir, exist_ok=True)
    # 切镜帧取相机：每抽帧点用当段相机（cuts 区间内最后生效机位）
    cuts = sorted(shot["cuts"], key=lambda c: c["frame"])
    frames = [f0 + int(i * (f1 - f0 - 1) / (N_FRAMES - 1))
              for i in range(N_FRAMES)]
    ok = 0
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 64
    sc.render.resolution_x, sc.render.resolution_y = 1280, 720
    sc.render.image_settings.file_format = "PNG"
    # 动画循环：求值帧映射（action 原范围循环）——绕开 NLA strip
    # 序列化丢失（5.3 非确定）——装配产物保持直接挂载
    act = sc.objects and next((o.animation_data.action for o in sc.objects
                               if o.type == "ARMATURE"
                               and o.animation_data
                               and o.animation_data.action), None)
    alen = int(act.frame_range[1] - act.frame_range[0]) or 114 if act else 114
    for fr in frames:
        cam = None
        for c in cuts:
            if c["frame"] <= fr:
                cam = sc.objects.get(c["camera"])
        if cam:
            sc.camera = cam
        eval_frame = ((fr - f0) % alen) + 1  # 段内偏移循环映射到 action 域
        sc.frame_set(eval_frame)
        sc.render.filepath = os.path.join(rdir, "shot_%s_f%04d.png"
                                          % (sid, fr))
        bpy.ops.render.render(write_still=True)
        ok += 1
    log("%s rendered=%d/%d dir=final/" % (sid, ok, N_FRAMES))
    return ok


def main():
    if "--shot" in sys.argv:
        i = int(sys.argv[sys.argv.index("--shot") + 1])
        plan = json.load(open(BD, encoding="utf-8"))
        render_shot(plan["shots"][i])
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
            if line.startswith("[RD]") and ("rendered=" in line
                                            or "FAIL" in line):
                print(line, flush=True)
                if "rendered=" in line:
                    import re
                    m = re.search(r"rendered=(\d+)", line)
                    if m:
                        total += int(m.group(1))
    log("SUMMARY frames=%d/64" % total)
    try:
        import mv_log
        mv_log.write_text("render_shots_summary.txt", "frames=%d" % total,
                          stage="s11_render")
    except Exception:
        pass


main()

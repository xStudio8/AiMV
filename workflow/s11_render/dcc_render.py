# -*- coding: utf-8 -*-
r"""逐段渲染（规范阶段：精调与渲染）——抽帧/全量 + 求值帧映射循环。
（原 blender/pipeline/render.py）

抽帧版（默认 8 帧/段）：python workflow/s11_render/dcc_render.py
全量版：python workflow/s11_render/dcc_render.py -- --full
单段：blender5.3 -b --factory-startup --python workflow/s11_render/dcc_render.py -- --shot <i>
求值帧映射：frame_set((f-f0)%alen+1)——动画循环在求值层实现（实证）。
"""
import bpy
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_MV_ROOT = _HERE
for _ in range(4):
    if os.path.isfile(os.path.join(_MV_ROOT, "mv_dcc_core.py")):
        break
    _MV_ROOT = os.path.dirname(_MV_ROOT)
sys.path.insert(0, _MV_ROOT)
import mv_dcc_core as core  # noqa: E402

SHOTS = core.SHOTS


def render_shot(shot, full=False):
    import bpy
    sid = shot["shot_id"]
    fp = os.path.join(SHOTS, sid, sid + ".blend")
    if not os.path.isfile(fp):
        core.log("RD", "%s FAIL 段工程不存在" % sid)
        return 0
    bpy.ops.wm.open_mainfile(filepath=fp)
    sc = bpy.context.scene
    f0, f1 = shot["frame_start"], shot["frame_end"]
    sub = "full" if full else "final"
    rdir = os.path.join(SHOTS, sid, "Render", sub)
    os.makedirs(rdir, exist_ok=True)
    # 求值帧映射基准（action 原范围）
    act = next((o.animation_data.action for o in sc.objects
                if o.type == "ARMATURE" and o.animation_data
                and o.animation_data.action), None)
    alen = (int(act.frame_range[1] - act.frame_range[0]) or 114) \
        if act else 114
    sc.render.engine = "CYCLES"  # EEVEE 大场景原生崩溃（实证）
    sc.cycles.samples = 64 if full else 32
    sc.render.resolution_x, sc.render.resolution_y = (
        (1280, 720) if not full else (1280, 720))
    sc.render.image_settings.file_format = "PNG"
    frames = range(f0, f1) if full else [f0 + int(i * (f1 - f0 - 1) / 7)
                                         for i in range(8)]
    cuts = sorted(shot["cuts"], key=lambda c: c["frame"])
    ok = 0
    for fr in frames:
        cam = None
        for c in cuts:
            if c["frame"] <= fr:
                cam = sc.objects.get(c["camera"])
        if cam:
            sc.camera = cam
        sc.frame_set(core.eval_frame(fr, f0, alen))  # 求值帧映射循环
        fpng = os.path.join(rdir, "f_%s_%04d.png" % (sid, fr))
        if full and os.path.isfile(fpng) and os.path.getsize(fpng) > 10000:
            continue  # 断点续渲（全量模式）
        bpy.ops.render.render(write_still=True)
        ok += 1
    core.log("RD", "%s %s rendered=%d/%d" %
             (sid, "full" if full else "frame", ok,
              len(frames) if not full else f1 - f0))
    return ok


def main_loop(full=False):
    plan = core.load_plan()
    total = 0
    for shot in plan["shots"]:
        total += render_shot(shot, full)
    core.log("RD", "SUMMARY frames=%d" % total)
    try:
        import mv_log
        mv_log.write_text("dcc_render_summary.txt",
                          "frames=%d full=%s" % (total, full), stage="s11_render")
    except Exception as e:
        core.log("RD", "report FAIL %s" % e)


if __name__ == "__main__":
    full = "--full" in sys.argv
    if "--shot" in sys.argv:
        i = int(sys.argv[sys.argv.index("--shot") + 1])
        plan = core.load_plan()
        render_shot(plan["shots"][i], full)
    else:
        main_loop(full)

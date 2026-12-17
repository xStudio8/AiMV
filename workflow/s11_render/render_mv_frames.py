# -*- coding: utf-8 -*-
"""通用抽帧验收：对注册表内各模型的新 Master 渲染关键帧 PNG，肉眼检查姿势。
只读打开，不改任何 .blend。
用法: blender -b --python render_mv_frames.py
"""
import bpy
import os

ROOT = r"d:\Project\VirtualStudio"
MASTER_DIR = os.path.join(ROOT, "Assets", "mv", "pro", "lib", "maps")
TMP = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__))))), "Saved", "MV", "Log",
    time.strftime("%Y%m%d"), "s11_render", "mv_frames")
FRAMES = [1000, 2500]
MODELS = {
    "WuWa": "WuWa_最初的声音_5.2_night_Master.blend",
    "Naraka": "Naraka_最初的声音_5.2_night_Master.blend",
    "HG_Abby": "HG_Abby_最初的声音_5.2_night_Master.blend",
    "SwordMaiden": "SwordMaiden_最初的声音_5.2_night_Master.blend",
}

for model, fname in MODELS.items():
    path = os.path.join(MASTER_DIR, fname)
    if not os.path.exists(path):
        print("SKIP", model, "no master", flush=True)
        continue
    bpy.ops.wm.open_mainfile(filepath=path)
    scn = bpy.context.scene
    scn.render.image_settings.file_format = "PNG"
    scn.render.resolution_x = 960
    scn.render.resolution_y = 540
    for fr in FRAMES:
        scn.frame_set(fr)
        bpy.context.view_layer.update()
        out = os.path.join(TMP, "%s_f%04d.png" % (model, fr))
        scn.render.filepath = out
        bpy.ops.render.render(write_still=True)
        print("FRAME_DONE", model, fr, out, flush=True)
    print("MODEL_DONE", model, flush=True)
print("ALL_FRAMES_DONE", flush=True)

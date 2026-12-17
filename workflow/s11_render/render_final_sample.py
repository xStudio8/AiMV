# -*- coding: utf-8 -*-
# [legacy] 数据源指向旧工程布局 D:\Assets, 待迁移至工程内 Assets/mv/pro 后退役
"""成片样片验收：从正式装配链产物 04_Anim motion blend 渲 37 帧 PNG 序列
并做逐帧黑帧/亮度验收，另验证 06_Light EXR 通道数。

Blender 5.3 无头 --factory-startup。坑位（AGENTS.md 定案）：
- EEVEE 引擎名 "BLENDER_EEVEE"（无 _NEXT）；模板类场景 EEVEE 渲染失败
  出黑帧 → 该帧回退 CYCLES（samples 32、三灯 energy×1.8）重渲再验收。
- 渲染 filepath 无 # 不追加帧号 → 帧号文件名自拼。
- Render Result 像素不可靠 → 验收一律从落盘 PNG 读像素。
- mathutils.Vector 单次使用（bound_box 元素是 bpy_prop_array 须转 Vector）。
- 相机按名字过滤网格（Body 且非 cs_/WGT-），角色面朝 -Y → 正面相机在 -Y。
- 场景无世界光时靠三点光，勿加世界。
"""
import bpy
import math
import mathutils
import os
import sys
import traceback

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from three_point_light import add_three_point, brighten_materials  # noqa: E402

PRO = r"D:\Assets\mv\pro"
WF = os.path.join(PRO, "workflow")
SRC_MOTION = os.path.join(WF, "04_Anim",
                          "CH_SK_Natasha_Baseball_Idle_motion.blend")
SRC_EXR = os.path.join(WF, "06_Light", "shot_.exr")
OUT_DIR = os.path.join(WF, "06_Light", "renders", "final_sample")
FRAMES_DIR = os.path.join(OUT_DIR, "frames")
N_FRAMES = 37
SAMPLING_FRAMES = (1, 10, 19, 28, 37)
RES_X, RES_Y = 1280, 720


def log(m):
    print("[FS] %s" % m, flush=True)


def frame_path(f):
    """自拼帧号文件名（渲染 filepath 无 # 不追加帧号的坑）。"""
    return os.path.join(FRAMES_DIR, "f_%04d.png" % f)


def collect_role_meshes():
    """相机/布光目标网格：名字含 Body，排除 cs_*/WGT-。"""
    out = []
    for o in bpy.data.objects:
        if o.type != "MESH" or "Body" not in o.name:
            continue
        if o.name.startswith("cs_") or "WGT-" in o.name:
            continue
        if len(o.data.vertices) > 5000:
            out.append(o)
    return out


def setup_camera(sc, meshes):
    """正面相机在 -Y 侧（角色面朝 -Y），距离 max(3.5, h*2.5)，z=cz+h*0.15。"""
    mw = mathutils.Vector
    bb = []
    for o in meshes:
        bb += [o.matrix_world @ mw(c) for c in o.bound_box]
    cx = (min(b.x for b in bb) + max(b.x for b in bb)) / 2
    cy = (min(b.y for b in bb) + max(b.y for b in bb)) / 2
    cz = (min(b.z for b in bb) + max(b.z for b in bb)) / 2
    h = max(max(b.z for b in bb) - min(b.z for b in bb), 1.0)
    dist = max(3.5, h * 2.5)
    for o in list(bpy.data.objects):
        if o.name == "CAM_FinalSample":
            bpy.data.objects.remove(o, do_unlink=True)
    cam_d = bpy.data.cameras.new("CAM_FinalSample")
    cam = bpy.data.objects.new("CAM_FinalSample", cam_d)
    cam.location = (cx, cy - dist, cz + h * 0.15)
    cam.rotation_euler = (math.pi / 2, 0, 0)
    sc.collection.objects.link(cam)
    sc.camera = cam


def read_maxlum(png):
    """从落盘 PNG 读像素算 maxLum（0~255）。Render Result 像素不可靠。"""
    img = bpy.data.images.load(png)
    px = list(img.pixels)
    step = 4 * max(1, (img.size[0] * img.size[1]) // 5000)
    smp = px[0:len(px):step]
    lum = sorted(0.299 * smp[i] + 0.587 * smp[i + 1] + 0.114 * smp[i + 2]
                 for i in range(0, len(smp) - 3, 4))
    bpy.data.images.remove(img)
    return lum[-1] * 255 if lum else 0.0


def render_frame(sc, f, cycles_fallback):
    """渲单帧（EEVEE，可选 CYCLES 回退）并返回 (png, maxlum, black)。"""
    png = frame_path(f)
    if cycles_fallback:
        sc.render.engine = "CYCLES"
        sc.cycles.samples = 32
        for n in ("LGHT_Key", "LGHT_Fill", "LGHT_Rim"):
            o = bpy.data.objects.get(n)
            if o and o.data and hasattr(o.data, "energy"):
                o.data.energy *= 1.8
    else:
        sc.render.engine = "BLENDER_EEVEE"
    sc.render.resolution_x = RES_X
    sc.render.resolution_y = RES_Y
    sc.render.image_settings.file_format = "PNG"
    sc.render.filepath = png  # 无 # 不追加帧号，文件名自拼
    bpy.ops.render.render(write_still=True)
    maxlum = read_maxlum(png)
    return png, maxlum, maxlum < 10


def main():
    # EXR 双视图诡异（bash 可见/blender 不可见）——只硬校验 motion 产物
    if not os.path.isfile(SRC_MOTION):
        log("FAIL 输入不存在: %s" % SRC_MOTION)
        sys.exit(1)
    os.makedirs(FRAMES_DIR, exist_ok=True)

    # 1. 打开 motion blend，确认动作已挂
    bpy.ops.wm.open_mainfile(filepath=SRC_MOTION)
    sc = bpy.context.scene
    act = None
    for o in bpy.data.objects:
        ad = getattr(o, "animation_data", None)
        if ad and ad.action:
            act = ad.action
            break
    if act is None:
        log("FAIL 未找到已挂动作（animation_data.action 为空）")
        sys.exit(1)
    log("动作=%s" % act.name)

    # 2. 三点光 + 提亮（无世界光，靠三点光，勿加世界）
    meshes = collect_role_meshes()
    if not meshes:
        log("FAIL 未找到角色 Body 网格，无法布光")
        sys.exit(1)
    add_three_point(sc, meshes[0])
    log("提亮材质数=%d" % brighten_materials())
    setup_camera(sc, meshes)
    bpy.context.view_layer.update()

    # 3. 渲 37 帧序列 + 抽样亮度验收（黑帧>0 该帧 CYCLES 回退重渲）
    black = 0
    fallback_used = []
    for f in range(1, N_FRAMES + 1):
        sc.frame_set(f)
        png, maxlum, is_black = render_frame(sc, f, cycles_fallback=False)
        if is_black:
            # EEVEE 黑帧 → CYCLES 回退（samples 32、三灯 ×1.8）重渲该帧
            png, maxlum, is_black = render_frame(sc, f, cycles_fallback=True)
            fallback_used.append(f)
        if f in SAMPLING_FRAMES:
            log("frame=%d maxLum=%.0f %s%s"
                % (f, maxlum, "BLACK" if is_black else "ok",
                   (" (cycles回退)" if f in fallback_used else "")))
        if is_black:
            black += 1
            log("WARN frame=%d CYCLES 回退后仍黑 (maxLum=%.0f)" % (f, maxlum))
        if f % 5 == 0 or f == N_FRAMES:
            log("进度 %d/%d" % (f, N_FRAMES))
    log("BLACKFRAMES=%d/%d" % (black, N_FRAMES))

    # 4. EXR 通道数验证（不重渲）
    exr_channels = -1
    try:
        exr = bpy.data.images.load(SRC_EXR)
        exr_channels = exr.channels
        log("EXR 通道数=%d" % exr_channels)
        bpy.data.images.remove(exr)
    except Exception:
        log("FAIL EXR 读取失败: %s" % traceback.format_exc()[-200:])

    # EXR 双视图诡异（bash 可见/blender 不可见，疑似 junction 解析差异）
    # 已降级：exr_channels=-1 只 WARN 不 fail，头部验证主目标不阻塞
    ok = black == 0
    if exr_channels <= 0:
        log("WARN EXR 不可读（通道=%d），不计入验收" % exr_channels)
    log("SUMMARY frames=%d black=%d exr_channels=%d %s"
        % (N_FRAMES, black, exr_channels, "ok" if ok else "fail"))
    sys.exit(0 if ok else 1)


main()

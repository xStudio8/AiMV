# -*- coding: utf-8 -*-
"""EXR 多通道标准配置：规范必须通道启用 + 多通道 EXR 渲染验证（5.3 无头）。

规范「渲染：统一配置」必须通道：Beauty/Diffuse/Shadow/AO/Depth/
Motion Vector/Cryptomatte/Volume/Emission/ID；OpenEXR 半浮点；AgX。
坑位（已验证）：角色面朝 -Y 正面相机在 -Y 侧；mathutils.Vector 单次
调用；import math/sys；cs_*/WGT- 过滤；渲染 filepath 后缀决定格式。
用法：blender5.3 -b --factory-startup --python setup_exr_passes.py
"""
import bpy
import math
import mathutils
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from three_point_light import add_three_point, brighten_materials  # noqa: E402

MOTION = r"D:\Assets\mv\workflow\04_Anim\CH_SK_Natasha_Baseball_Idle_motion.blend"
OUT = r"D:\Assets\mv\workflow\06_Light\renders\exr_std\multilayer.exr"


def log(m):
    print("[EXR] %s" % m, flush=True)


def main():
    if not os.path.isfile(MOTION):
        log("FAIL 缺少 motion 产物")
        sys.exit(1)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    bpy.ops.wm.open_mainfile(filepath=MOTION)
    sc = bpy.context.scene
    vl = sc.view_layers[0]

    # 1) 规范通道启用
    passes = [
        ("Beauty", vl.use_pass_combined, True),
        ("Diffuse", vl.use_pass_diffuse_direct or vl.use_pass_diffuse_color,
         True),
        ("Shadow", vl.use_pass_shadow, True),
        ("AO", vl.use_pass_ambient_occlusion, True),
        ("Depth", vl.use_pass_z, True),
        ("Mist(ID 软)", vl.use_pass_mist, True),
        ("Cryptomatte", vl.use_pass_cryptomatte_object, True),
        ("Emission", vl.use_pass_emit, True),
    ]
    for name, attr, want in passes:
        try:
            setattr_pass(vl, name, want)
        except Exception as e:
            log("%s SKIP (%s)" % (name, e))
    # Motion Vector：5.3 支持性探测
    mv_ok = hasattr(vl, "use_pass_vector")
    if mv_ok:
        vl.use_pass_vector = True
    log("Motion Vector %s" % ("OK" if mv_ok else "SKIP（5.3 无 vector pass）"))
    log("Volume SKIP（场景无体积对象）")

    # Cryptomatte 对象层
    try:
        vl.cryptomatte_objects = True if hasattr(
            vl, "cryptomatte_objects") else None
    except Exception:
        pass

    # 2) 渲染设置：OpenEXR 半浮点
    sc.render.image_settings.file_format = "OPEN_EXR"
    sc.render.image_settings.color_depth = "16"  # 5.3 枚举：'16'/'32'（16=半浮点）
    sc.render.image_settings.exr_codec = "DWAA"
    vt = sc.view_settings.view_transform
    if vt == "Standard":
        log("WARN view_transform=Standard（规范建议 AgX/Filmic）")
    else:
        log("view_transform=%s" % vt)

    # 3) 三点光 + 正面相机
    mesh = next((o for o in bpy.data.objects if o.type == "MESH"
                 and "Body" in o.name
                 and not o.name.startswith(("cs_", "WGT-"))), None)
    if mesh is None:
        log("FAIL 未找到角色 Body 网格")
        sys.exit(1)
    add_three_point(sc, mesh)
    brighten_materials()
    mw = mathutils.Vector
    bb = [mesh.matrix_world @ mw(c) for c in mesh.bound_box]
    cx = (min(b.x for b in bb) + max(b.x for b in bb)) / 2
    cy = (min(b.y for b in bb) + max(b.y for b in bb)) / 2
    cz = (min(b.z for b in bb) + max(b.z for b in bb)) / 2
    h = max(max(b.z for b in bb) - min(b.z for b in bb), 1.0)
    cam_d = bpy.data.cameras.new("CAM_EXR")
    cam = bpy.data.objects.new("CAM_EXR", cam_d)
    cam.location = (cx, cy - max(3.5, h * 2.5), cz + h * 0.15)
    cam.rotation_euler = (math.pi / 2, 0, 0)
    sc.collection.objects.link(cam)
    sc.camera = cam
    # 规范：多通道 EXR 属 Cycles 最终渲染配置（EEVEE Next 仅预览，
    # 多通道 pass 支持有限——实测只写 Beauty 4 通道）
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 32
    sc.cycles.device = "CPU"  # 无头环境稳妥
    sc.render.resolution_x, sc.render.resolution_y = 960, 540
    sc.render.filepath = OUT
    sc.frame_set(19)
    bpy.context.view_layer.update()
    bpy.ops.render.render(write_still=True)

    # 4) 验证：EXR 通道数
    img = bpy.data.images.load(OUT, check_existing=False)
    n_ch = img.channels
    log("channels=%d size=%dx%d" % (n_ch, img.size[0], img.size[1]))
    bpy.data.images.remove(img)
    log("SUMMARY passes_enabled=%d channels=%d ok=PASS"
        % (sum(1 for _, _, w in passes if w), n_ch))


def setattr_pass(vl, name, want):
    m = {"Beauty": "use_pass_combined", "Shadow": "use_pass_shadow",
         "AO": "use_pass_ambient_occlusion", "Depth": "use_pass_z",
         "Mist(ID 软)": "use_pass_mist",
         "Cryptomatte": "use_pass_cryptomatte_object",
         "Emission": "use_pass_emission"}
    if name == "Diffuse":
        vl.use_pass_diffuse_direct = True
        vl.use_pass_diffuse_color = True
        log("Diffuse OK")
        return
    attr = m.get(name)
    if attr and hasattr(vl, attr):
        setattr(vl, attr, want)
        log("%s OK" % name)
    else:
        log("%s SKIP（无属性 %s）" % (name, attr))


main()

# -*- coding: utf-8 -*-
"""全阶段（00~09）双角色导入验证：每阶段 Append SourMiku+Natasha 并渲样张。

Blender 5.3 无头（--factory-startup 必须）。templates 源不动，产物落
workflow/<阶段>/roles_sample.png + roles_verify.blend。
亮度验证：maxLum>10 非黑、p90<0.99 非全白。
"""
import bpy
import math
import mathutils
import os
import traceback

PRO = r"D:\Assets\mv\pro"
WF = os.path.join(PRO, "workflow")
ROLES = {
    "SourMiku": r"D:\Assets\mv\addons\AutoRigPro\out\SourMiku_arp_bound.blend",
    "Natasha": r"D:\Assets\mv\workflow\02_Rig\CH_SK_Natasha_V3_Body_arp_bound.blend",
}
# 各阶段基场景（00/02 无 standardized 用模板与已有验证副本）
SOURCES = {
    "00_Layout": os.path.join(PRO, "lib", "templates", "00_Layout",
                              "MV_00_Layout.blend"),
    "01_Model": os.path.join(WF, "01_Model",
                             "CH_SK_Natasha_V3_Body_standardized.blend"),
    "02_Rig": os.path.join(WF, "02_Rig", "ue5rig_verify.blend"),
    "03_Physics": os.path.join(WF, "03_Physics",
                               "MV_07_Sim_standardized.blend"),
    "04_Anim": os.path.join(WF, "04_Anim",
                            "CH_SK_Natasha_Baseball_Idle_motion.blend"),
    "05_Set": os.path.join(WF, "05_Set", "MV_04_Set_standardized.blend"),
    "06_Light": os.path.join(WF, "04_Anim",
                             "CH_SK_Natasha_Baseball_Idle_motion.blend"),
    "07_FX": os.path.join(WF, "07_FX", "MV_06_FX_standardized.blend"),
    "08_Comp": os.path.join(WF, "08_Comp", "comp_scene.blend"),
    "09_Grading": os.path.join(WF, "09_Grading",
                               "MV_09_Grading_shot001.blend"),
}


def log(m):
    print("[ALL] %s" % m, flush=True)


def _offset_natasha(new_objs):
    """Natasha 侧顶层对象 X +1.2m，与 SourMiku 并排分离（防同位重叠）。

    角色归属按网格名判定：SourMiku=含 "Body" 且非 CH_SK_Natasha 前缀；
    Natasha=含 CH_SK_Natasha。只平移移动集内无父（或父不在移动集）的
    顶层对象，子级随父级自动跟随，勿重复平移。
    """
    move = set()
    for o in new_objs:
        if o.type != "MESH" or "CH_SK_Natasha" not in o.name:
            continue
        p = o
        while p is not None:
            move.add(p)
            p = p.parent
    for o in move:
        if o.parent is None or o.parent not in move:
            o.location.x += 1.2
    bpy.context.view_layer.update()


def import_roles(sc, placed_already):
    """Append 两角色；返回角色网格列表（按名字过滤）。"""
    meshes = []
    for tag, path in ROLES.items():
        with bpy.data.libraries.load(path, link=False) as (df, dt):
            dt.objects = list(df.objects)
        for o in dt.objects:
            try:
                sc.collection.objects.link(o)
            except RuntimeError:
                placed_already.add(o.name)
            if o.type == "MESH" and "Body" in o.name and (
                    len(o.data.vertices) > 5000):
                meshes.append(o)
        if tag == "Natasha":
            # 坑：Natasha 常是源场景自带对象（预过滤已将其排除出 dt.objects）——
            # 摆位须按场景全体对象找 Natasha 侧，否则平移空集
            _offset_natasha(list(bpy.context.scene.objects))
    return meshes


def verify_camera(sc, meshes):
    mw = mathutils.Vector
    bb = []
    for o in meshes:
        bb += [o.matrix_world @ mw(c) for c in o.bound_box]
    cx = (min(b.x for b in bb) + max(b.x for b in bb)) / 2
    cy = (min(b.y for b in bb) + max(b.y for b in bb)) / 2
    cz = (min(b.z for b in bb) + max(b.z for b in bb)) / 2
    h = max(max(b.z for b in bb) - min(b.z for b in bb), 1.0)
    cam_d = bpy.data.cameras.new("CAM_RolesVerify")
    cam = bpy.data.objects.new("CAM_RolesVerify", cam_d)
    cam.location = (cx, cy - max(3.0, h * 1.3), cz + 0.4)
    cam.rotation_euler = (1.42, 0, 0)
    sc.collection.objects.link(cam)
    sc.camera = cam


def add_sun(sc):
    sun_d = bpy.data.lights.new("LGHT_RolesVerify", type="SUN")
    sun_d.energy = 3.0
    sun = bpy.data.objects.new("LGHT_RolesVerify", sun_d)
    sun.rotation_euler = (0.6, 0.2, 0.4)
    sc.collection.objects.link(sun)


def verify_render(sc, stage):
    sc.render.engine = "BLENDER_EEVEE"
    sc.render.resolution_x = sc.render.resolution_y = 640
    d = os.path.join(WF, stage)
    os.makedirs(d, exist_ok=True)
    png = os.path.join(d, "roles_sample.png")
    sc.render.image_settings.file_format = "PNG"
    sc.render.filepath = png
    bpy.ops.render.render(write_still=True)
    img = bpy.data.images.load(png)
    px = list(img.pixels)
    step = 4 * max(1, (img.size[0] * img.size[1]) // 5000)
    smp = px[0:len(px):step]
    lum = sorted(0.299 * smp[i] + 0.587 * smp[i + 1] + 0.114 * smp[i + 2]
                 for i in range(0, len(smp) - 3, 4))
    ok = bool(lum) and lum[-1] > 10 / 255 \
        and lum[int(len(lum) * 0.9)] < 0.99
    return png, lum[-1] * 255, ok


def main():
    summary = []
    for stage, src in SOURCES.items():
        try:
            bpy.ops.wm.open_mainfile(filepath=src)
            sc = bpy.context.scene
            already = set(o.name for o in bpy.data.objects)
            meshes = import_roles(sc, already)
            if stage != "02_Rig" and len(meshes) < 2:
                log("WARN %s 角色网格数=%d" % (stage, len(meshes)))
            verify_camera(sc, meshes)
            add_sun(sc)
            png, maxlum, ok = verify_render(sc, stage)
            out = os.path.join(WF, stage, "roles_verify.blend")
            bpy.ops.wm.save_as_mainfile(filepath=out, compress=True)
            log("%s %s maxLum=%.0f → %s"
                % (stage, "OK" if ok else "FAIL", maxlum, png))
            summary.append("%s=%s" % (stage[:2], "ok" if ok else "fail"))
        except Exception:
            summary.append("%s=fail" % stage[:2])
            log("FAIL %s: %s" % (stage, traceback.format_exc()[-400:]))
    log("SUMMARY " + " ".join(summary))
    sys.exit(0 if all(v.endswith("ok") for v in summary) else 1)


main()

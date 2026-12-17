# -*- coding: utf-8 -*-
"""全阶段（00~09）三点光重渲：单太阳光旧版 → 三点光新版样张。

Blender 5.3 无头（--factory-startup 必须）。templates 源不动，产物覆盖
workflow/<阶段>/roles_sample.png + roles_verify.blend。
每阶段：open → Append SourMiku+Natasha → 角色网格收集（名字含 Body，
排除 cs_*/WGT-）→ add_three_point（Key/Fill 移相机侧）+ brighten_materials
→ 相机对准角色组 bbox（960×540，动作正前方 +Y 侧 rotation (π/2,0,π)）
→ 渲样张 → 从落盘 PNG 读 maxLum/p90 验证（>10 非黑、<0.99 非全白）。
08_Comp 特殊：渲染走合成节点树（scene.render 已接 EXR），跳过布光只重渲。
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
ROLES = {
    "SourMiku": r"D:\Assets\mv\addons\AutoRigPro\out\SourMiku_arp_bound.blend",
    "Natasha": r"D:\Assets\mv\workflow\02_Rig\CH_SK_Natasha_V3_Body_arp_bound.blend",
}
# 各阶段基场景（与 verify_all_stages.py 相同）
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
    print("[RL] %s" % m, flush=True)


def collect_role_meshes():
    """角色网格收集：名字含 Body，排除 cs_*/WGT-。"""
    out = []
    for o in bpy.data.objects:
        if o.type != "MESH" or "Body" not in o.name:
            continue
        if o.name.startswith("cs_") or "WGT-" in o.name:
            continue
        if len(o.data.vertices) > 5000:
            out.append(o)
    return out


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
    """Append 两角色（跳过已存在的同名对象）；返回角色网格列表。"""
    for _tag, path in ROLES.items():
        with bpy.data.libraries.load(path, link=False) as (df, dt):
            dt.objects = [n for n in df.objects if n not in placed_already]
        for o in dt.objects:
            try:
                sc.collection.objects.link(o)
            except RuntimeError:
                placed_already.add(o.name)
        if _tag == "Natasha":
            # 坑：Natasha 常是源场景自带对象（预过滤后 dt.objects 可能为空）——
            # 条件勿挂 dt.objects，否则摆位整体跳过；按场景全体对象找 Natasha 侧
            _offset_natasha(list(bpy.context.scene.objects))
    return collect_role_meshes()


def group_bbox(meshes):
    """角色组 bbox（翻转前须 view_layer.update()）。"""
    mw = mathutils.Vector
    bb = []
    for o in meshes:
        bb += [o.matrix_world @ mw(c) for c in o.bound_box]
    return bb


ANIM_STAGES = {"02_Rig", "04_Anim", "06_Light"}  # 动画阶段面朝 +Y，其余 -Y


def setup_camera(sc, bb, anim=True):
    """动画阶段相机放动作正前方（+Y 侧）；静态角色阶段面朝 -Y 用 -Y 侧。
    距离取高度与组宽双因子：双角色分离后 span 变宽，须拉远保证全身。"""
    cx = (min(b.x for b in bb) + max(b.x for b in bb)) / 2
    cy = (min(b.y for b in bb) + max(b.y for b in bb)) / 2
    cz = (min(b.z for b in bb) + max(b.z for b in bb)) / 2
    h = max(max(b.z for b in bb) - min(b.z for b in bb), 1.0)
    span = max(max(b.x for b in bb) - min(b.x for b in bb),
               max(b.y for b in bb) - min(b.y for b in bb), 1.0)
    dist = max(3.5, h * 1.3, span * 1.2) * 1.1  # +10% 余量：双角色分离后构图更宽，抵消边缘裁切
    for o in list(bpy.data.objects):
        if o.name == "CAM_RolesVerify":
            bpy.data.objects.remove(o, do_unlink=True)
    cam_d = bpy.data.cameras.new("CAM_RolesVerify")
    cam = bpy.data.objects.new("CAM_RolesVerify", cam_d)
    if anim:
        cam.location = (cx, cy + dist, cz + h * 0.15)  # 随身高上移视线中心，防头顶被上缘裁切
        cam.rotation_euler = (math.pi / 2, 0, math.pi)
    else:
        cam.location = (cx, cy - dist, cz + h * 0.15)
        cam.rotation_euler = (math.pi / 2, 0, 0)
    sc.collection.objects.link(cam)
    sc.camera = cam


def lights_to_camera_side(anim=True):
    """Key/Fill 同步移到相机侧：add_three_point 默认 y<0，动画阶段取反。"""
    if not anim:
        return
    for name in ("LGHT_Key", "LGHT_Fill"):
        o = bpy.data.objects.get(name)
        if o and o.location.y < 0:
            o.location.y = -o.location.y


def relight_setup(sc, meshes, stage):
    """三点光 + 提亮 + 相机。返回 (bb, n_bright)。"""
    target = meshes[0]
    bb = group_bbox(meshes)
    anim = stage in ANIM_STAGES
    add_three_point(sc, target)
    lights_to_camera_side(anim)
    n = brighten_materials()
    setup_camera(sc, bb, anim)
    bpy.context.view_layer.update()
    return n


def _render_lum(sc, png):
    """渲染并从落盘 PNG 读 (maxlum, p90)。"""
    sc.render.image_settings.file_format = "PNG"
    sc.render.filepath = png  # 无 # 不追加帧号
    bpy.ops.render.render(write_still=True)
    img = bpy.data.images.load(png)
    px = list(img.pixels)
    step = 4 * max(1, (img.size[0] * img.size[1]) // 5000)
    smp = px[0:len(px):step]
    lum = sorted(0.299 * smp[i] + 0.587 * smp[i + 1] + 0.114 * smp[i + 2]
                 for i in range(0, len(smp) - 3, 4))
    bpy.data.images.remove(img)
    maxlum = lum[-1] * 255 if lum else 0.0
    p90 = lum[int(len(lum) * 0.9)] * 255 if lum else 0.0
    return maxlum, p90


def verify_render(sc, stage):
    sc.render.resolution_x = 960
    sc.render.resolution_y = 540
    d = os.path.join(WF, stage)
    os.makedirs(d, exist_ok=True)
    png = os.path.join(d, "roles_sample.png")
    tmp = os.path.join(d, "roles_sample_relight_tmp.png")
    # 先 EEVEE；黑帧（00/01/04/07 模板类场景 EEVEE 渲染失败）回退 CYCLES
    sc.render.engine = "BLENDER_EEVEE"
    maxlum, p90 = _render_lum(sc, tmp)
    if maxlum <= 10:
        sc.render.engine = "CYCLES"
        sc.cycles.samples = 32
        # CYCLES 对能量响应比 EEVEE 低，Key 4.0 下样张偏暗（maxLum 17~22）；
        # 样张渲染一次性，直接提亮三灯不恢复（最小改动，不动 three_point_light 签名）
        for _n in ("LGHT_Key", "LGHT_Fill", "LGHT_Rim"):
            _o = bpy.data.objects.get(_n)
            if _o and _o.data and hasattr(_o.data, "energy"):
                _o.data.energy *= 1.8
        maxlum, p90 = _render_lum(sc, tmp)
    ok = maxlum > 10 and p90 < 0.99 * 255
    if ok:
        os.replace(tmp, png)
    else:
        os.remove(tmp)  # fail 不覆盖 verify_all 的基线样张
    return png, maxlum, p90, ok


def main():
    summary = []
    failed = False
    for stage, src in SOURCES.items():
        try:
            bpy.ops.wm.open_mainfile(filepath=src)
            sc = bpy.context.scene
            already = set(o.name for o in bpy.data.objects)
            meshes = import_roles(sc, already)
            if stage == "08_Comp":
                # 合成树场景：渲染走 scene.render（合成节点已接 EXR），
                # 三点光无用（渲的是合成节点），跳过布光只重渲样张。
                log("%s 跳过布光（合成节点树），直接重渲样张" % stage)
                if sc.camera is None:
                    # 坑：comp_scene 无活动相机 → "Cannot render, no camera"
                    # 兜底建临时相机对准场景内容 bbox
                    mw = mathutils.Vector
                    bb = []
                    for o in sc.objects:
                        if o.type == "MESH":
                            bb += [o.matrix_world @ mw(c)
                                   for c in o.bound_box]
                    if bb:
                        cx = (min(b.x for b in bb) + max(b.x for b in bb)) / 2
                        cy = (min(b.y for b in bb) + max(b.y for b in bb)) / 2
                        cz = (min(b.z for b in bb) + max(b.z for b in bb)) / 2
                        hh = max(max(b.z for b in bb) - min(b.z for b in bb),
                                 1.0)
                        sp = max(max(b.x for b in bb) - min(b.x for b in bb),
                                 max(b.y for b in bb) - min(b.y for b in bb),
                                 1.0)
                    else:
                        cx, cy, cz, hh, sp = 0, 0, 1, 1.0, 1.0
                    cd = bpy.data.cameras.new("CAM_RolesVerify")
                    cam = bpy.data.objects.new("CAM_RolesVerify", cd)
                    cam.location = (cx, cy - max(3.5, sp * 1.5), cz + 0.4)
                    cam.rotation_euler = (math.pi / 2, 0, 0)
                    sc.collection.objects.link(cam)
                    sc.camera = cam
                    log("%s 无相机，已建临时相机兜底" % stage)
            else:
                if len(meshes) < 2:
                    log("WARN %s 角色网格数=%d" % (stage, len(meshes)))
                if not meshes:
                    raise RuntimeError("未找到角色 Body 网格，无法布光")
                nb = relight_setup(sc, meshes, stage)
                log("%s 三点光布好（提亮材质 %d 个）" % (stage, nb))
            png, maxlum, p90, ok = verify_render(sc, stage)
            out = os.path.join(WF, stage, "roles_verify.blend")
            bpy.ops.wm.save_as_mainfile(filepath=out, compress=True)
            log("%s %s maxLum=%.0f p90=%.0f → %s"
                % (stage, "OK" if ok else "FAIL", maxlum, p90, png))
            summary.append("%s=%s" % (stage[:2], "ok" if ok else "fail"))
            if not ok:
                failed = True
        except Exception:
            failed = True
            summary.append("%s=fail" % stage[:2])
            log("FAIL %s: %s" % (stage, traceback.format_exc()[-300:]))
    log("SUMMARY " + " ".join(summary))
    sys.exit(1 if failed else 0)


main()

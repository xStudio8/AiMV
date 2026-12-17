# -*- coding: utf-8 -*-
"""标准三点光共享原语：Key/Fill/Rim 动态布光 + 材质提亮（Blender 无头）。

被 s08_light 的 three_point_light 兼容层与 s05_set 预演装配共用；
不包含任何阶段入口或演示代码。
"""
import math

import bpy
import mathutils


def _bbox_center_height(target):
    mw = mathutils.Vector
    bb = [target.matrix_world @ mw(c) for c in target.bound_box]
    cx = (min(b.x for b in bb) + max(b.x for b in bb)) / 2
    cy = (min(b.y for b in bb) + max(b.y for b in bb)) / 2
    cz = (min(b.z for b in bb) + max(b.z for b in bb)) / 2
    h = max(max(b.z for b in bb) - min(b.z for b in bb), 1.0)
    return cx, cy, cz, h


def _clear_lights():
    for o in list(bpy.data.objects):
        if o.type == "LIGHT" and o.name.startswith("LGHT_"):
            bpy.data.objects.remove(o, do_unlink=True)


def _place_lights(scene, cx, cy, cz, h, r,
                  key_energy=4.0, fill_energy=1.5, rim_energy=2.5):
    """在 (cx,cy,cz) 中心、半径 r 处布 Key/Fill/Rim，返回灯参数表。"""
    lights = [
        ("LGHT_Key", key_energy, (cx + r * 0.7, cy - r * 0.7, cz + r * 0.6)),
        ("LGHT_Fill", fill_energy, (cx - r * 0.8, cy - r * 0.5, cz + r * 0.3)),
        ("LGHT_Rim", rim_energy, (cx, cy + r * 0.9, cz + r * 0.8)),
    ]
    for name, energy, loc in lights:
        ld = bpy.data.lights.new(name, type="AREA")
        ld.energy = energy
        ld.size = h * 0.8
        o = bpy.data.objects.new(name, ld)
        o.location = loc
        d = mathutils.Vector((cx, cy, cz)) - mathutils.Vector(loc)
        o.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
        scene.collection.objects.link(o)
    return lights


def add_three_point(scene, target_mesh, key_energy=4.0, fill_energy=1.5,
                    rim_energy=2.5):
    """标准三点光：Key 相机侧上方 45°，Fill 对侧低强度，Rim 背后轮廓。
    位置从 target_mesh bbox 动态计算；先移除旧 LGHT_* 灯。"""
    _clear_lights()
    cx, cy, cz, h = _bbox_center_height(target_mesh)
    return _place_lights(scene, cx, cy, cz, h, h * 1.2,
                         key_energy, fill_energy, rim_energy)


def add_three_point_group(scene, meshes, key_energy=4.0, fill_energy=1.5,
                          rim_energy=2.5):
    """多角色组三点光：bbox 取 meshes 联合包围盒（组中心/组高）。
    组内间距大时 Rim/布光半径拉远：r = max(h*1.2, 组宽*0.6)。"""
    _clear_lights()
    bb = []
    for m in meshes:
        bb.extend(m.matrix_world @ mathutils.Vector(c) for c in m.bound_box)
    cx = (min(b.x for b in bb) + max(b.x for b in bb)) / 2
    cy = (min(b.y for b in bb) + max(b.y for b in bb)) / 2
    cz = (min(b.z for b in bb) + max(b.z for b in bb)) / 2
    h = max(max(b.z for b in bb) - min(b.z for b in bb), 1.0)
    span = max(max(b.x for b in bb) - min(b.x for b in bb),
               max(b.y for b in bb) - min(b.y for b in bb), 1.0)
    r = max(h * 1.2, span * 0.6)
    return _place_lights(scene, cx, cy, cz, h, r,
                         key_energy, fill_energy, rim_energy)


def brighten_materials(min_gray=0.45):
    """Base Color 为默认值或低于 min_gray 的设 0.5 灰（防黑剪影）；有贴图跳过。"""
    n = 0
    for m in bpy.data.materials:
        if not m.node_tree:
            continue
        bsdf = next((nd for nd in m.node_tree.nodes
                     if nd.type == "BSDF_PRINCIPLED"), None)
        if bsdf is None:
            continue
        bc = bsdf.inputs["Base Color"]
        if bc.links:
            continue
        r, g, b, _a = bc.default_value
        if (abs(r - 0.8) < 1e-3 and abs(g - 0.8) < 1e-3) or \
                (r + g + b) / 3 < min_gray:
            bc.default_value = (0.5, 0.5, 0.5, 1)
            n += 1
    return n


# math is part of the historical public surface; keep it importable.
__all__ = ["add_three_point", "add_three_point_group", "brighten_materials"]

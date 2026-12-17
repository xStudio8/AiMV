"""Export Alembic (ABC) animation cache from a motion blend for UE import.

Blender 5.3 headless, --factory-startup.

Input : D:\\Assets\\mv\\pro\\workflow\\04_Animation\\CH_SK_Natasha_Baseball_Idle_motion.blend
Output: D:\\Assets\\mv\\pro\\workflow\\04_Animation\\cache\\CH_SK_Natasha_Baseball_Idle.abc

Rules (AGENTS.md 成片样片验收闭环 / motion 链纪律):
- 角色面朝 -Y（本脚本不改朝向，只导缓存）。
- 只导角色网格（名字含 Body），排除 cs_*/WGT- 控制器网格与 UE5 Manny 类外来对象。
- 骨架一并选中（ABC 记录形变网格需 armature 在选集内）。
- mathutils.Vector 单次构造；import math/sys 显式；PoseBone 无 matrix_world，
  用 pose_bone.matrix.to_translation() 取世界位置。
"""

import math
import os
import sys
import traceback

import bpy
from mathutils import Vector

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
SRC_BLEND = r"D:\Assets\mv\workflow\04_Animation\CH_SK_Natasha_Baseball_Idle_motion.blend"
OUT_DIR = r"D:\Assets\mv\workflow\04_Animation\cache"
OUT_ABC = os.path.join(OUT_DIR, "CH_SK_Natasha_Baseball_Idle.abc")

FPS = 30
START = 1
END = 37
MIN_BYTES = 100 * 1024  # validation threshold: >100KB

EXCLUDE_PREFIXES = ("cs_", "WGT-", "CS_")  # 控制器网格/ARP rig 自带命名


def log(msg):
    print("[ABC] %s" % msg)


def is_excluded(name):
    n = name.lower()
    for p in EXCLUDE_PREFIXES:
        if n.startswith(p.lower()):
            return True
    return False


def find_targets():
    """Find character mesh (name contains 'Body', not cs_/WGT-, not UE5 Manny
    foreign objects) and its armature."""
    meshes = [
        o for o in bpy.data.objects
        if o.type == 'MESH'
        and "body" in o.name.lower()
        and not is_excluded(o.name)
        and "manny" not in o.name.lower()
        and "metahuman" not in o.name.lower()
    ]
    if not meshes:
        raise RuntimeError("no character Body mesh found in scene")

    armatures = []
    for m in meshes:
        for mod in m.modifiers:
            if mod.type == 'ARMATURE' and mod.object:
                armatures.append(mod.object)
    if not armatures:
        armatures = [o for o in bpy.data.objects if o.type == 'ARMATURE']
    if not armatures:
        raise RuntimeError("no armature driving the Body mesh found")
    return meshes, armatures


def select_only(objects):
    bpy.ops.object.select_all(action='DESELECT')
    for o in objects:
        o.select_set(True)
    # active must be in the selection for export ops
    bpy.context.view_layer.objects.active = objects[0]


def read_abc_magic(path):
    """Read binary head of the ABC file; return b'Ogawa' if valid Ogawa."""
    with open(path, "rb") as f:
        head = f.read(512)
    if b"Ogawa" in head:
        return "Ogawa"
    # HDF5 superblock magic for legacy Alembic
    if head[:8] == b"\x89HDF\r\n\x1a\n" or b"HDF" in head[:64]:
        return "HDF5"
    return None


def main():
    log("open blend: %s" % SRC_BLEND)
    bpy.ops.wm.open_mainfile(filepath=SRC_BLEND)
    log("opened: %s" % bpy.path.basename(bpy.data.filepath))

    meshes, armatures = find_targets()
    mesh_names = ",".join(m.name for m in meshes)
    arm_names = ",".join(a.name for a in armatures)
    log("targets: mesh=%s armature=%s" % (mesh_names, arm_names))

    # sanity: character faces -Y, log pose root position for the record
    scene = bpy.context.scene
    frame_mid = (START + END) // 2
    scene.frame_set(frame_mid)
    for m in meshes:
        loc = m.matrix_world.to_translation()
        # Vector constructed in a single call (纪律: mathutils.Vector 单次)
        v = Vector((loc.x, loc.y, loc.z))
        log("mesh %s world loc @f%d = (%.3f, %.3f, %.3f)" % (m.name, frame_mid, v.x, v.y, v.z))

    export_objs = list(meshes) + list(armatures)
    select_only(export_objs)

    os.makedirs(OUT_DIR, exist_ok=True)

    try:
        bpy.ops.wm.alembic_export(
            filepath=OUT_ABC,
            start=START,
            end=END,
            xsamples=1,
            gsamples=1,
            sh_open=0.0,
            sh_close=1.0,
            # 坑：alembic_export 无 frame_rate 参数（帧率取场景 fps）
            flatten=True,          # 单网格层级，UE 友好
            uvs=True,
            face_sets=False,       # 不导 face sets，UE 导入更稳
            selected=True,         # 只导选中：角色网格 + 骨架
            triangulate=False,
            packuv=False,
            subdiv_schema=False,
            apply_subdiv=False,
        )
    except Exception:
        tail = traceback.format_exc()[-200:]
        log("FAIL %s" % tail)
        sys.exit(1)

    if not os.path.isfile(OUT_ABC):
        log("FAIL abc not created: %s" % OUT_ABC)
        sys.exit(1)

    size = os.path.getsize(OUT_ABC)
    size_kb = int(size / 1024)
    if size <= MIN_BYTES:
        log("FAIL abc too small: %d bytes (<=%d)" % (size, MIN_BYTES))
        sys.exit(1)
    log("EXPORT size=%dKB" % size_kb)

    fmt = read_abc_magic(OUT_ABC)
    if fmt is None:
        log("FAIL unknown abc magic (not Ogawa/HDF5)")
        sys.exit(1)
    log("format=%s" % fmt)

    log("SUMMARY mesh=%s frames=%d abc=%dKB format=%s ok"
        % (meshes[0].name, END - START + 1, size_kb, fmt))


main()

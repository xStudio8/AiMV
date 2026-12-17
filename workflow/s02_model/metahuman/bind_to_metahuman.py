# -*- coding: utf-8 -*-
"""
bind_to_metahuman.py — 通用「角色 -> 标准 MetaHuman 变形骨架」绑定工具。

对任意导入 Blender 的蒙皮角色, 给定「源骨名 -> MetaHuman 骨名」映射表, 自动完成:
    1) 映射          : 源骨顶点组 -> 目标 MetaHuman 骨顶点组
    2) 权重转移      : 顶点在源骨上的权重按映射累加到目标骨
    3) 补占位骨      : 为模板中存在、角色缺失的骨创建零权重顶点组(中性占位)
    4) 重挂 MetaHuman : Armature 修改器目标改为 master_skeleton 的 root
    5) 清理源骨架     : 删除被拉入的源 armature(可选)

以 master_skeleton.blend (1184 骨纯变形模板, root) 为干净底, append 角色网格。

================================================================================
用法
================================================================================
无参数运行走下方 CONFIG 默认值(默认对 WuWa 做 identity passthrough demo):

    blender -b --factory-startup --python bind_to_metahuman.py

也可用环境变量覆盖(适合批量/脚本化):

    MV_TEMPLATE   纯变形模板 .blend  (默认 Assets/mv/pro/lib/_rigs/master_skeleton.blend)
    MV_CHAR       角色 .blend 路径   (含网格+源骨架). 留空=操作当前已打开文件
    MV_MESH       要绑定的网格物体名(逗号分隔可多个)
    MV_SRC_ARM    源骨架物体名(可选; 缺省从网格的 Armature 修改器自动探测)
    MV_MAP        映射表 JSON 路径(可选; 缺省=仅 identity passthrough: 源骨名已是
                  MetaHuman 骨名则原样保留, 否则丢弃并告警)
    MV_OUT        输出 .blend 路径
    MV_CLEAN      1/0 是否删除源骨架(默认 1)
    MV_PLACEHOLDER 1/0 是否补占位骨(默认 1)
    MV_NORM       1/0 是否逐顶点归一化权重(默认 1)
    MV_VERIFY     1/0 是否四元数摆骨验证(默认 1)

================================================================================
映射表 JSON 格式
================================================================================
    {
      "spine_01": "spine_01",          # 同名直接写自己
      "upper_arm.L": "upperarm_l",     # Blender/Rigify -> MetaHuman
      "upper_arm.R": "upperarm_r",
      "FingerA_1.L": "index_01_l",
      "_drop_this_bone": null          # 值为 null/空 -> 丢弃该源骨
    }
    规则: 源骨名在表里 -> 转到目标名; 不在表里但本身就是 MetaHuman 骨名 -> 保留;
         都不满足 -> 丢弃(除非 MV_DROP_UNMAPPED=0 则保留原样, 见 CONFIG)。

注意: MetaHuman 身体骨命名与 Manny/UE 完全一致 (spine_01/upperarm_l/thigh_l...),
所以已绑 Manny 的角色无需映射表, identity passthrough 即可零成本重绑。
"""
import bpy
import os
import json
import math

# =============================================================================
# CONFIG (可被同名环境变量覆盖)
# =============================================================================
# <工程根>（本文件在 workflow/s02_model/metahuman/ 下，上溯 3 级到 Scripts/MV）
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                    "..", "..", ".."))
TEMPLATE = os.environ.get("MV_TEMPLATE",
    os.path.join(ROOT, r"Assets\mv\pro\lib\_rigs\master_skeleton.blend"))
CHAR = os.environ.get("MV_CHAR",
    os.path.join(ROOT, r"Assets\mv\pro\lib\char\WuWa\WuWa_MV-待整理.blend"))
MESH = os.environ.get("MV_MESH", "R2T1QianXiaMd20011_LOD0")
SRC_ARM = os.environ.get("MV_SRC_ARM", "")          # 空=自动探测
MAP_FILE = os.environ.get("MV_MAP", "")             # 空=identity passthrough
OUT = os.environ.get("MV_OUT",
    os.path.join(ROOT, r"Assets\mv\pro\lib\char\WuWa\WuWa_MV_meta.blend"))
CLEAN = os.environ.get("MV_CLEAN", "1") == "1"
PLACEHOLDER = os.environ.get("MV_PLACEHOLDER", "1") == "1"
NORM = os.environ.get("MV_NORM", "1") == "1"
VERIFY = os.environ.get("MV_VERIFY", "1") == "1"
DROP_UNMAPPED = os.environ.get("MV_DROP_UNMAPPED", "1") == "1"


# =============================================================================
# 工具函数
# =============================================================================
def log(*a):
    print("[bind]", *a)


def load_mapping(path):
    if not path:
        return {}
    with open(path, "r", encoding="utf-8") as f:
        m = json.load(f)
    # 过滤掉值为 null/空 的显式丢弃项 (保留为 {src: None} 以便识别"主动丢弃")
    return m


def template_root():
    for o in bpy.data.objects:
        if o.type == "ARMATURE" and o.name == "root":
            return o
    raise RuntimeError("模板中找不到 'root' 骨架")


def effective_mapping(mesh, explicit, tbone_names):
    """返回 {源组名: 目标骨名}. 显式映射优先; 否则源名本身是 MetaHuman 骨名则保留。"""
    eff = {}
    vg_names = [g.name for g in mesh.vertex_groups]
    for nm in vg_names:
        if nm in explicit:
            tgt = explicit[nm]
            if tgt:                      # 非空 -> 映射
                eff[nm] = tgt
            else:                        # 显式 null -> 主动丢弃
                eff[nm] = None
        elif nm in tbone_names:          # 已是 MetaHuman 骨名 -> 原样保留
            eff[nm] = nm
        else:
            eff[nm] = None if DROP_UNMAPPED else nm
    return eff


def transfer_weights(mesh, eff, tbone_names, normalize):
    """按 eff 把源组权重转移/累加到目标组, 可选归一化。返回统计。"""
    vg_index = {g.name: g.index for g in mesh.vertex_groups}
    # 预创建目标组
    for src, tgt in eff.items():
        if tgt and tgt not in vg_index:
            ng = mesh.vertex_groups.new(name=tgt)
            vg_index[tgt] = ng.index

    # 累加 (src, v) -> weight
    accum = {}
    for v in mesh.data.vertices:
        for g in v.groups:
            sname = mesh.vertex_groups[g.group].name
            tgt = eff.get(sname)
            if not tgt:
                continue
            ti = vg_index[tgt]
            key = (ti, v.index)
            accum[key] = accum.get(key, 0.0) + g.weight

    for (ti, vi), w in accum.items():
        mesh.vertex_groups[ti].add([vi], w, "REPLACE")

    if normalize:
        for v in mesh.data.vertices:
            tot = 0.0
            for g in v.groups:
                tot += g.weight
            if tot > 1e-5 and abs(tot - 1.0) > 1e-4:
                s = 1.0 / tot
                for g in v.groups:
                    mesh.vertex_groups[g.group].add([v.index], g.weight * s, "REPLACE")

    # 统计
    matched = sum(1 for s, t in eff.items() if t and t in tbone_names)
    dropped = sum(1 for s, t in eff.items() if not t)
    created_targets = sum(1 for s, t in eff.items()
                          if t and t not in [x for x in eff if x != s])
    return matched, dropped


def add_placeholder_groups(mesh, tbone_names):
    existing = {g.name for g in mesh.vertex_groups}
    n = 0
    for b in tbone_names:
        if b not in existing:
            mesh.vertex_groups.new(name=b)
            n += 1
    return n


def quaternion_pose_verify(mesh, root, bone="pelvis", angle=0.5):
    """四元数模式摆骨验证(规避 Euler 在 QUATERNION 模式下失效的坑)。返回跟随顶点比例。"""
    import bmesh
    pb = root.pose.bones[bone]
    pb.rotation_mode = "QUATERNION"

    def verts_world():
        bpy.context.view_layer.update()
        dg = bpy.context.evaluated_depsgraph_get()
        mev = mesh.evaluated_get(dg)
        bm = bmesh.new(); bm.from_mesh(mev.data)
        M = mev.matrix_world
        cs = [M @ v.co for v in bm.verts]
        bm.free()
        return cs

    rest = verts_world()
    q = (math.cos(angle / 2), 0.0, 0.0, math.sin(angle / 2))
    pb.rotation_quaternion = q
    posed = verts_world()
    moved = sum(1 for a, b in zip(rest, posed) if (a - b).length > 1e-4)
    pb.rotation_quaternion = (1, 0, 0, 0)
    bpy.context.view_layer.update()
    return moved, len(rest)


# =============================================================================
# 主流程
# =============================================================================
def main():
    explicit = load_mapping(MAP_FILE)
    log("模板:", TEMPLATE)
    log("角色:", CHAR or "(当前文件)")
    log("网格:", MESH)
    log("映射表:", MAP_FILE or "(identity passthrough)")

    mesh_names = [m.strip() for m in MESH.split(",") if m.strip()]
    meshes = []
    src_arms = set()

    if CHAR:
        # 直接在角色文件里操作: 打开 -> 删无关对象(去污染) -> 导入 MetaHuman root
        bpy.ops.wm.open_mainfile(filepath=CHAR)
        meshes = [bpy.data.objects[n] for n in mesh_names if bpy.data.objects.get(n)]
        if not meshes:
            raise RuntimeError("角色文件中找不到网格: " + str(mesh_names))
        for mesh in meshes:
            for mod in mesh.modifiers:
                if mod.type == "ARMATURE" and mod.object:
                    src_arms.add(mod.object.name)
        # 去污染: 只保留 目标网格 + 源骨架
        keep = set(id(m) for m in meshes)
        for n in src_arms:
            o = bpy.data.objects.get(n)
            if o:
                keep.add(id(o))
        for o in list(bpy.data.objects):
            if id(o) not in keep:
                bpy.data.objects.remove(o, do_unlink=True)
        # 导入 MetaHuman root (纯骨架单对象, 可靠)
        # 记录已有对象名, 导入后挑"新出现的 root"——角色文件自带的 root(如 Manny)不算
        before = set(bpy.data.objects.keys())
        bpy.ops.wm.append(filepath=TEMPLATE,
                          directory=TEMPLATE.replace("\\", "/") + "/Object/",
                          filename="root")
        root = None
        for o in bpy.data.objects:
            if o.type == "ARMATURE" and o.name not in before and o.name.startswith("root"):
                root = o
                break
        if root is None:
            root = bpy.data.objects.get("root.001") or bpy.data.objects.get("root")
    else:
        # 操作当前文件(默认已是模板底)
        bpy.ops.wm.open_mainfile(filepath=TEMPLATE)
        root = template_root()
        meshes = [bpy.data.objects[n] for n in mesh_names if bpy.data.objects.get(n)]
        for mesh in meshes:
            for mod in mesh.modifiers:
                if mod.type == "ARMATURE" and mod.object:
                    src_arms.add(mod.object.name)

    if SRC_ARM:
        src_arms = {SRC_ARM}
    if root is None:
        raise RuntimeError("找不到 MetaHuman root 骨架")

    tbone_names = set(b.name for b in root.data.bones)
    log("模板骨架 root: %d 骨" % len(tbone_names))
    log("待绑定网格: %d  探测源骨架: %s" % (len(meshes), list(src_arms)))

    # 3) 逐网格: 映射 + 权重转移 + 补占位骨 + 重挂
    for mesh in meshes:
        eff = effective_mapping(mesh, explicit, tbone_names)
        matched, dropped = transfer_weights(mesh, eff, tbone_names, NORM)
        placeholders = add_placeholder_groups(mesh, tbone_names) if PLACEHOLDER else 0
        # 重挂到 MetaHuman root
        for mod in mesh.modifiers:
            if mod.type == "ARMATURE":
                mod.object = root
        # 删除被显式映射为 None / 非 MetaHuman 的旧源组
        drop_names = [s for s, t in eff.items() if not t]
        for s in drop_names:
            vg = mesh.vertex_groups.get(s)
            if vg:
                mesh.vertex_groups.remove(vg)
        log("  %-30s 组匹配=%d 丢弃=%d 占位=%d 重挂=root" %
            (mesh.name, matched, dropped, placeholders))

    # 4) 清理源骨架(只删本角色的源骨架, 不动 MetaHuman root)
    if CLEAN:
        for o in list(bpy.data.objects):
            if o.type == "ARMATURE" and o is not root and o.name in src_arms:
                log("  删除源骨架:", o.name)
                bpy.data.objects.remove(o, do_unlink=True)
        # 把 MetaHuman root 统一命名回 'root'
        if root.name != "root":
            root.name = "root"

    # 5) 验证
    if VERIFY and meshes:
        moved, total = quaternion_pose_verify(meshes[0], root)
        log("摆骨验证 pelvis: %d/%d 顶点跟随 (%.1f%%)" %
            (moved, total, 100.0 * moved / total))

    # 6) 打包贴图等外部资源, 使成品自包含(避免相对路径解析不到导致外观丢失)
    n = 0
    for img in bpy.data.images:
        if img.filepath and img.packed_file is None and img.source == "FILE":
            try:
                img.pack()
                n += 1
            except Exception as e:
                log("  打包失败(跳过):", img.name, e)
    log("  已打包 %d 张贴图到 .blend (自包含)" % n)

    # 7) 保存
    bpy.ops.wm.save_as_mainfile(filepath=OUT)
    log("已保存:", OUT)


if __name__ == "__main__":
    main()

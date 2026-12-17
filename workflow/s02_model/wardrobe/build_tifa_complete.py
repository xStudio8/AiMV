"""把 Tifa-FF7Remake 的 PC0002_00_lod0.fbx 组装成干净 .blend + FBX（中间产物）。

更正：本产物没有 UE 导入消费链（三个导入脚本的扫描根都不覆盖 _ready），
旧 docstring 声称「可直接进 UE」无证据；FBX_UE_READY=False 由 doctor 校验。

源资产本身带完整头部（705 骨 / 10 Submesh / 82073 顶点 / Zmax 1.726 m），
但 FBX 内 0 材质 0 贴图；贴图是同目录 64 张 TGA。

通道语义取自同目录 Scene.tbscene（Marmoset Toolbag 场景，10 个材质块）:
  _C = Albedo(BaseColor, sRGB)  _N = Normal  _M = Microsurface/Metalness/Cavity
  _O = Occlusion  _A = Alpha(头发)  _B / _NB / 颜色名 = 场景未引用，登记不接线

Submesh -> 材质组 依据蒙皮骨骼实测认定（PART_MAP，如 Submesh_6 是头发、
Submesh_7 是脸皮肤）；未登记的子网格按骨骼权重比例回退。
全部证据写进输出目录 material_map.json，改 PART_MAP 重跑即可覆盖。

用法:
  blender.exe -b --python build_tifa_complete.py -- --out <目录>
"""
import argparse
import json
import os
import shutil

FBX_UE_READY = False  # 无 UE 导入消费链，禁止直接进 UE
import sys
from collections import Counter

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
# 自举: wardrobe→s02_model→workflow→Scripts/MV→Scripts→工程根
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", "..", "..", ".."))
SRC = os.path.join(ROOT, "Assets", "mv", "pro", "lib", "char", "FinalFantasy", "Tifa-FF7Remake")
FBX = os.path.join(SRC, "PC0002_00_lod0.fbx")
TEX_ROOT = os.path.join(SRC, "Textures")

SUFFIX = {
    "C": "basecolor",
    "N": "normal",
    "M": "roughness",
    "O": "occlusion",
    "A": "alpha",
}
# Scene.tbscene 未引用但属于同一组的后缀：登记节点、不接线，避免拆出碎片材质
EXTRA_SUFFIX = {"B", "NB", "NG", "NI", "NO", "CL",
                "blue", "green", "red", "yellow"}


def groups_from_textures():
    """按 '<组名>_<通道后缀>.tga' 分组，返回 {组名: {通道: 相对路径}}。"""
    out = {}
    for dp, _, fns in os.walk(TEX_ROOT):
        for fn in sorted(fns):
            if not fn.lower().endswith(".tga"):
                continue
            rel = os.path.relpath(os.path.join(dp, fn), TEX_ROOT).replace("\\", "/")
            stem = os.path.splitext(fn)[0]
            parts = stem.rsplit("_", 1)
            suffix = parts[1] if len(parts) == 2 else ""
            if suffix in SUFFIX:
                group, chan = parts[0], SUFFIX[suffix]
            elif suffix in EXTRA_SUFFIX:
                group, chan = parts[0], "unassigned"
            else:
                group, chan = stem, "unassigned"
            sub = os.path.dirname(rel)
            key = (sub + "/" if sub else "") + group
            out.setdefault(key, {}).setdefault(chan, []).append(rel)
    return out


def make_material(name, channels, out_tex_dir):
    mat = bpy.data.materials.new("M_" + name.replace("/", "_"))
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    links = nt.links
    used = []
    for chan, rels in sorted(channels.items()):
        for rel in sorted(rels):
            src = os.path.join(TEX_ROOT, *rel.split("/"))
            dst = os.path.join(out_tex_dir, *rel.split("/"))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            if not os.path.isfile(dst):
                shutil.copy2(src, dst)
            img = bpy.data.images.load(dst, check_existing=True)
            img.filepath = "//Textures/" + rel
            img.colorspace_settings.name = "sRGB" if chan == "basecolor" else "Non-Color"
            node = nt.nodes.new("ShaderNodeTexImage")
            node.image = img
            node.label = chan + " : " + os.path.basename(rel)
            node.location = (-600, -260 * len(used))
            if chan == "basecolor":
                links.new(node.outputs["Color"], bsdf.inputs["Base Color"])
            elif chan == "normal":
                nrm = nt.nodes.new("ShaderNodeNormalMap")
                nrm.location = (-320, -260)
                links.new(node.outputs["Color"], nrm.inputs["Color"])
                links.new(nrm.outputs["Normal"], bsdf.inputs["Normal"])
            elif chan == "roughness":
                links.new(node.outputs["Color"], bsdf.inputs["Roughness"])
            elif chan == "alpha":
                links.new(node.outputs["Color"], bsdf.inputs["Alpha"])
            # occlusion / unassigned: 只登记节点，不接线（Principled 无 AO 输入）
            used.append(dict(channel=chan, file=rel, connected=chan in SUFFIX.values()))
    mat["texture_group"] = name
    return mat, used


def submesh_stats(obj):
    vg_names = {g.index: g.name for g in obj.vertex_groups}
    verts = obj.data.vertices
    zs = [(obj.matrix_world @ v.co).z for v in verts]
    n = max(1, len(verts))
    head = hair = eye = mouth = 0
    for v in verts:
        blob = " ".join(vg_names.get(g.group, "") for g in v.groups)
        if "Head" in blob or "Forehead" in blob:
            head += 1
        if "Hair" in blob:
            hair += 1
        if any(k in blob for k in ("Eye", "Brow", "Lash", "Lid", "Glabella")):
            eye += 1
        if any(k in blob for k in ("Teeth", "Tong", "Lip")):
            mouth += 1
    top = Counter(g.group for v in verts for g in v.groups).most_common(6)
    return dict(name=obj.name, verts=len(verts), zmax=round(max(zs), 3),
                zmin=round(min(zs), 3), head_weighted=head,
                head_ratio=round(head / n, 3), hair_ratio=round(hair / n, 3),
                eye_ratio=round(eye / n, 3), mouth_ratio=round(mouth / n, 3),
                top_bones=[vg_names.get(i, "?") for i, _ in top])


# 按蒙皮骨骼实测认定的部件归属（Blender 5.2 导入 PC0002_00_lod0.fbx 后统计）
PART_MAP = {
    "Submesh_0": ("PC0002_00_BodyA", "C_Hip_a / Suspender / Belt：裙与腰胯服装"),
    "Submesh_1": ("PC0002_00_BodyB", "Protector / Calf / Foot：护腿与鞋"),
    "Submesh_2": ("PC0002_00_Head", "L_Earring_* / C_FaceBase_a：耳饰与面部基座"),
    "Submesh_3": ("PC0002_00_Eye", "L_Eye / R_Eye：眼球"),
    "Submesh_4": ("PC0002_00_Head", "L_Brow_* / Glabella：眉毛"),
    "Submesh_5": ("PC0002_00_Head", "Ulash / Ulid / Dlid：睫毛与眼睑"),
    "Submesh_6": ("PC0002_00_Hair", "C_HairBase_a 18050 + Hair*Phy：主体头发"),
    "Submesh_7": ("PC0002_00_Head", "C_Head_a 3208 / Nose / Chin：面部皮肤"),
    "Submesh_8": ("Common_Mouth_Player", "C_Dteeth / C_Uteeth / Tong：牙舌口腔"),
    "Submesh_9": ("PC0002_00_BodyA", "C_Spine_d / Shoulder：上身皮肤与肩"),
}


def pick_group(st):
    """优先用实测部件表；未登记的 Submesh 按骨骼比例回退。"""
    if st["name"] in PART_MAP:
        group, why = PART_MAP[st["name"]]
        return group, "bone_weight_evidence: " + why
    if st["hair_ratio"] >= 0.4:
        return "PC0002_00_Hair", "回退：Hair 骨权重占比高"
    if st["head_ratio"] >= 0.3:
        return "PC0002_00_Head", "回退：Head 骨权重占比高"
    if st["mouth_ratio"] >= 0.4:
        return "Common_Mouth_Player", "回退：牙/舌骨权重占比高"
    if st["eye_ratio"] >= 0.4:
        return "PC0002_00_Eye", "回退：眼/眉骨权重占比高"
    return "PC0002_00_BodyB", "回退：其余服装/配件"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(SRC, "_ready"))
    ap.add_argument("--fbx", default=FBX)
    args = ap.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    out = os.path.abspath(args.out)
    os.makedirs(out, exist_ok=True)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=args.fbx)
    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    arms = [o for o in bpy.data.objects if o.type == "ARMATURE"]
    if not meshes or not arms:
        raise RuntimeError("FBX 导入后缺少网格或骨架")
    arm = arms[0]

    groups = groups_from_textures()
    materials, used_by_group = {}, {}
    for key, chans in sorted(groups.items()):
        mat, used = make_material(key, chans, os.path.join(out, "Textures"))
        materials[key] = mat
        used_by_group[key] = used

    stats = [submesh_stats(o) for o in meshes]
    assignments = []
    for o, st in zip(meshes, stats):
        group, why = pick_group(st)
        mat = materials.get(group)
        if mat is None:
            group, why, mat = "PC0002_00_BodyB", "启发式结果缺材质，回退 BodyB", materials["PC0002_00_BodyB"]
        o.data.materials.clear()
        o.data.materials.append(mat)
        st.update(assigned_material=mat.name, rule=why)
        assignments.append(st)

    # 合并成单一网格（UE SkeletalMesh 的 section 模型），保留 705 骨骨架
    meshes.sort(key=lambda o: len(o.data.vertices), reverse=True)
    bpy.ops.object.select_all(action="DESELECT")
    for o in meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    bpy.ops.object.join()
    body = bpy.context.view_layer.objects.active
    body.name = "Tifa_PC0002_00_Complete"
    body.data.name = "Tifa_PC0002_00_Complete_Mesh"
    if not any(m.type == "ARMATURE" for m in body.modifiers):
        mod = body.modifiers.new("Armature", "ARMATURE")
        mod.object = arm
    arm.name = "Tifa_PC0002_00_Skeleton"

    blend_path = os.path.join(out, "Tifa_PC0002_00_Complete.blend")
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=blend_path, compress=True, relative_remap=True)

    bpy.ops.object.select_all(action="DESELECT")
    body.select_set(True)
    arm.select_set(True)
    bpy.context.view_layer.objects.active = body
    fbx_path = os.path.join(out, "Tifa_PC0002_00_Complete.fbx")
    bpy.ops.export_scene.fbx(
        filepath=fbx_path, use_selection=True,
        object_types={"ARMATURE", "MESH"}, add_leaf_bones=False,
        bake_anim=False, use_mesh_modifiers=True, mesh_smooth_type="FACE",
        path_mode="RELATIVE", embed_textures=False)

    manifest = dict(
        source_fbx=os.path.relpath(args.fbx, ROOT).replace("\\", "/"),
        source_scene="Assets/mv/pro/lib/char/FinalFantasy/Tifa-FF7Remake/Scene.tbscene",
        channel_semantics=dict(C="Albedo/BaseColor sRGB", N="Normal", M="Microsurface/Metalness/Cavity -> Roughness",
                               O="Occlusion(登记未接线)", A="Alpha", B="场景未引用，登记未接线"),
        mapping_basis="bone_weight_evidence",
        review_required=False,
        review_hint="PART_MAP 是蒙皮骨骼实测结果；如需改归属，编辑 PART_MAP 后重跑",
        texture_groups={k: dict(material=materials[k].name, files=v) for k, v in used_by_group.items()},
        submesh_assignments=assignments,
        outputs=dict(blend=os.path.basename(blend_path), fbx=os.path.basename(fbx_path),
                     textures_rel="Textures/"),
    )
    with open(os.path.join(out, "material_map.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)

    print("BUILD_OK meshe_verts=%d bones=%d materials=%d images=%d out=%s"
          % (len(body.data.vertices), len(arm.data.bones), len(bpy.data.materials),
             len(bpy.data.images), out))


if __name__ == "__main__":
    main()

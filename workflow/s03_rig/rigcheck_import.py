# -*- coding: utf-8 -*-
"""以 ue5rig.blend 的标准 Manny 为参照，导入其他角色并做 Rig 对照检查。

背景（实测 ue5rig.blend）：
  * 单位 METRIC / scale_length=0.01，即 1 Blender 单位 = 1 cm（UE 约定）；30 fps
  * Armature ``root``：276 骨（209 deform + 67 控制），UE Manny 命名 34/34 命中
  * Mesh ``SKM_Manny_LOD0``：48779 顶点，110 顶点组全部命中骨架骨名，
    Armature modifier -> ``root``，零权重 0/302，脚底 z≈0，身高 180.6 cm

用法（必须把标准文件作为 -b 打开，不要在脚本里 open_mainfile）：
  blender.exe --factory-startup -b MV/pro/bak/template_legacy/ue5rig.blend ^
      --python Scripts/MV/workflow/s03_rig/rigcheck_import.py -- ^
      --src <源 .blend 或 .fbx> --collection <集合名> --label <名字>

可选参数：
  --objects 名1,名2      只导入指定对象（.blend 源，优先于 --collection）
  --height-object NAME   用指定网格的包围盒高度作为源模型身高（默认取顶点数最多的网格）
  --height CM            直接给定源模型身高（cm），优先于 --height-object
  --gap 80               与标准模型的并排间距（cm）
  --out <.blend>        输出场景路径（默认 _rigcheck/<label>_rigcheck.blend）
  --allow-unbound        显式豁免 Rig 结论（只想导入并排看时），否则 RIG 不合格
                         会让顶层 verdict=FAIL / 退出码 1

输出（全部落盘，不覆盖任何既有资产）：
  MV/pro/lib/char/_rigcheck/<label>_rigcheck.blend   并排场景
  MV/pro/lib/char/_rigcheck/<label>_front.png        正面对照图
  MV/pro/lib/char/_rigcheck/<label>_threeq.png       三分之四对照图
  MV/pro/lib/char/_rigcheck/<label>_rigcheck.json    mv_report envelope

顶层 verdict 覆盖「导入 + 对齐 + 渲染 + 保存 + Rig 结构」；
Rig 结构单列 rig_verdict 与逐项结论，不隐瞒。
"""
from __future__ import annotations

import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_SETUP = os.path.dirname(os.path.dirname(_HERE))       # Scripts/MV
_WUWA = os.path.join(_SETUP, "pipelines", "wuwa")     # wuwapipe 所在目录
for _p in (_SETUP, _WUWA):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import bpy  # noqa: E402
import wuwapipe as wp  # noqa: E402
from mathutils import Matrix, Vector  # noqa: E402

GEN = "RIGCHECK_IMPORT"
ROLE = os.path.join(wp.ROOT, "MV", "pro", "lib", "char")
OUT_DIR = os.path.join(ROLE, "_rigcheck")
REF_ARM_NAME = "root"
REF_MESH_NAME = "SKM_Manny_LOD0"
UE_SCALE_LENGTH = 0.01
MIN_GROUP_HIT_RATIO = 0.90
BBOX_MIN_RATIO, BBOX_MAX_RATIO = 0.5, 2.0
NON_ROLE_MESH_KEYS = ("plane", "平面", "面光源", "shadow", "背景", "grid", "ground")


def parse(argv):
    out, i = {}, 0
    while i < len(argv):
        k = argv[i]
        if k.startswith("--"):
            key = k[2:]
            if i + 1 < len(argv) and not argv[i + 1].startswith("--"):
                out[key] = argv[i + 1]
                i += 2
            else:
                out[key] = True
                i += 1
        else:
            i += 1
    return out


def bbox_world(objs):
    pts = []
    for o in objs:
        if o.type != 'MESH':
            continue
        for c in o.bound_box:
            pts.append(o.matrix_world @ Vector(c))
    if not pts:
        raise RuntimeError("没有可用于计算包围盒的网格")
    lo = [min(p[i] for p in pts) for i in range(3)]
    hi = [max(p[i] for p in pts) for i in range(3)]
    return lo, hi


def dims(lo, hi):
    return [round(hi[i] - lo[i], 4) for i in range(3)]


def is_role_mesh(o):
    """排除 MMD 常见大平板/面光源：它们带 scale≈206，缩放后会变成遮住画面的巨板。

    这些物体仍参与统一变换（保持层级），但不进包围盒判据与渲染。
    """
    return not any(k in o.name.lower() for k in NON_ROLE_MESH_KEYS)


def append_blend(run, src, collection, names):
    before = set(bpy.data.objects.keys())
    loaded_coll = []
    with bpy.data.libraries.load(src, link=False) as (data_from, data_to):
        if names:
            want = set(names)
            data_to.objects = [n for n in data_from.objects if n in want]
        elif collection:
            if collection not in list(data_from.collections):
                raise RuntimeError("源 .blend 没有 collection %r；可用: %s"
                                   % (collection, list(data_from.collections)[:20]))
            data_to.collections = [collection]
        else:
            data_to.objects = [n for n in data_from.objects]
    grp = bpy.data.collections.new("IMPORT_" + (collection or "objects"))
    bpy.context.scene.collection.children.link(grp)
    for c in (data_to.collections or []):
        if c is None:
            continue
        loaded_coll.append(c)
        for o in c.objects:
            if o.name not in before and o.name not in grp.objects:
                grp.objects.link(o)
    for o in (data_to.objects or []):
        if o is not None and o.name not in grp.objects:
            grp.objects.link(o)
    new_all = [o for o in bpy.data.objects if o.name not in before]
    new_meshes = [o for o in new_all if o.type == 'MESH']
    return new_meshes, new_all, len(loaded_coll)


def import_fbx(run, src):
    before = set(bpy.data.objects.keys())
    run.op(bpy.ops.import_scene.fbx(filepath=src), "import_fbx")
    new_all = [o for o in bpy.data.objects if o.name not in before]
    return [o for o in new_all if o.type == 'MESH'], new_all


def setup_camera(scene, center, width, height):
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.render.resolution_x = 1400
    scene.render.resolution_y = 800
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.film_transparent = False
    scene.display.shading.light = "STUDIO"
    scene.display.shading.color_type = "MATERIAL"
    scene.display.shading.show_shadows = True
    scene.display.shading.show_cavity = True
    cd = bpy.data.cameras.new("RigCheckCam")
    cam = bpy.data.objects.new("RigCheckCam", cd)
    scene.collection.objects.link(cam)
    scene.camera = cam
    cd.type = "ORTHO"
    cd.ortho_scale = max(width * 1.12, height * 1.12 * 1400.0 / 800.0)
    # 模型至少在相机前 width*1.6+300 cm 处，默认 clip_end=1000 会把两个角色
    # 一起裁掉（只剩近处 custom shape 的三角形），必须显式放大远裁剪面。
    cd.clip_start = 0.01
    cd.clip_end = 100000.0
    return cam


def render_view(run, scene, cam, path, center, width, tag):
    dist = width * 1.6 + 300.0
    if tag == "threeq":
        loc = Vector((center[0] + dist * 0.45, center[1] - dist, center[2] + 60.0))
    else:
        loc = Vector((center[0], center[1] - dist, center[2]))
    cam.location = loc
    cam.rotation_euler = (Vector(center) - loc).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = path
    run.op(bpy.ops.render.render(write_still=True), "render_" + tag)
    run.require_fresh(path, "image_" + tag)
    return path


def structure_checks(objs, ref_arm, ref_lo, ref_hi):
    """Rig 结构判据：回答「新模型能否被标准变形骨架正确驱动」。

    注意：ue5rig.blend 的 ``root`` 是 IK/FK 控制架（67 控制骨 / 90 约束 /
    32 custom shapes），**不能**直接拿它给别的网格绑定——跨网格移植会把大量
    骨拉离 rest 导致网格爆炸。这里只判「新网格自己有没有挂到骨架、顶点组
    命名是否对齐标准变形骨名」，不要求挂到这个控制架 root。
    """
    bone_names = set(b.name for b in ref_arm.data.bones if b.use_deform)
    groups, arm_mods, zero, sampled, n_bound = set(), [], 0, 0, 0
    for m in objs:
        groups |= set(g.name for g in m.vertex_groups)
        has_mod = False
        for mod in m.modifiers:
            if mod.type == 'ARMATURE':
                arm_mods.append((m.name, mod.object.name if mod.object else None))
                if mod.object:
                    has_mod = True
        n_bound += int(has_mod)
        step = max(1, len(m.data.vertices) // 400)
        for i in range(0, len(m.data.vertices), step):
            sampled += 1
            if not m.data.vertices[i].groups:
                zero += 1
    hit = len(groups & bone_names)
    hit_ratio = hit / len(groups) if groups else 0.0
    lo, hi = bbox_world(objs)
    ref_dim = dims(ref_lo, ref_hi)
    new_dim = dims(lo, hi)
    pose_ok = (BBOX_MIN_RATIO < new_dim[0] / ref_dim[0] < BBOX_MAX_RATIO
               and BBOX_MIN_RATIO < new_dim[2] / ref_dim[2] < BBOX_MAX_RATIO)
    checks = {
        "has_vertex_groups": len(groups) > 0,
        "groups_match_standard_deform_bones": hit_ratio >= MIN_GROUP_HIT_RATIO,
        "no_zero_weight_verts": zero == 0,
        "armature_modifier_present": len(objs) > 0 and n_bound == len(objs),
        "rest_pose_close_to_standard": pose_ok,
    }
    detail = {
        "vertex_groups": len(groups),
        "groups_in_standard_deform_bones": hit,
        "group_hit_ratio": round(hit_ratio, 4),
        "zero_weight_sampled": "%d/%d" % (zero, sampled),
        "bound_meshes": "%d/%d" % (n_bound, len(objs)),
        "armature_modifiers": arm_mods[:8],
        "new_bbox_dim": new_dim,
        "standard_bbox_dim": ref_dim,
        "standard_rig": {
            "bones": len(ref_arm.data.bones),
            "deform_bones": len(bone_names),
            "control_bones": len(ref_arm.data.bones) - len(bone_names),
            "pose_constraints": sum(len(pb.constraints) for pb in ref_arm.pose.bones),
            "note": "root 是 IK/FK 控制架，绑定前须剥成纯变形骨架；"
                    "MMD 多部件网格走工程 MetaHuman / ARP 权重转移链路",
        },
    }
    return checks, detail


def main():
    args = parse(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    src = os.path.abspath(str(args.get("src", "")))
    label = str(args.get("label") or os.path.splitext(os.path.basename(src))[0])
    os.makedirs(OUT_DIR, exist_ok=True)
    out_blend = os.path.abspath(str(args.get("out") or os.path.join(OUT_DIR, label + "_rigcheck.blend")))
    report = os.path.abspath(str(args.get("report") or os.path.join(OUT_DIR, label + "_rigcheck.json")))
    png_front = os.path.join(OUT_DIR, label + "_front.png")
    png_threeq = os.path.join(OUT_DIR, label + "_threeq.png")
    gap = float(args.get("gap", 80.0))
    collection = str(args["collection"]) if args.get("collection") else None
    names = [s for s in str(args.get("objects", "")).split(",") if s] or None

    run = wp.Run(GEN, report, status=wp.ROUTE_PROBE, sources=[bpy.data.filepath, src],
                 payload={"scope": "import+align+render+save+rig_structure",
                          "label": label, "src": src, "standard_blend": bpy.data.filepath})

    if not os.path.isfile(src):
        run.fail("源模型不存在: %s" % src)
    ref_arm = bpy.data.objects.get(REF_ARM_NAME)
    ref_mesh = bpy.data.objects.get(REF_MESH_NAME)
    run.check("standard_rig_present",
              bool(ref_arm) and ref_arm.type == 'ARMATURE' and len(ref_arm.data.bones) > 100,
              "%d bones" % (len(ref_arm.data.bones) if ref_arm else 0))
    run.check("standard_mesh_present", bool(ref_mesh) and ref_mesh.type == 'MESH')
    unit = bpy.context.scene.unit_settings
    run.check("unit_is_ue_centimeter", abs(unit.scale_length - UE_SCALE_LENGTH) < 1e-4,
              "scale_length=%s fps=%s" % (unit.scale_length, bpy.context.scene.render.fps))
    ue_hits = sum(1 for b in ("pelvis", "spine_01", "head", "upperarm_l",
                              "lowerarm_l", "hand_l", "thigh_l", "calf_l",
                              "foot_l", "ball_l", "ik_foot_l", "ik_hand_l")
                  if b in ref_arm.data.bones)
    run.check("standard_bone_names", ue_hits == 12, "%d/12" % ue_hits)
    ref_lo, ref_hi = bbox_world([ref_mesh])
    ref_height = ref_hi[2] - ref_lo[2]
    run.check("standard_height_plausible", 150.0 < ref_height < 210.0,
              "%.2f cm" % ref_height)

    if src.lower().endswith(".blend"):
        imported, imported_all, n_coll = append_blend(run, src, collection, names)
    else:
        imported, imported_all = import_fbx(run, src)
        n_coll = 0
    bpy.context.view_layer.update()
    excluded = [o.name for o in imported if not is_role_mesh(o)]
    imported = [o for o in imported if is_role_mesh(o)]
    run.payload["excluded_non_role_meshes"] = excluded
    run.check("imported_role_meshes", len(imported) > 0,
              "%d role meshes / %d excluded / collections=%d"
              % (len(imported), len(excluded), n_coll))
    run.payload["imported_meshes"] = [o.name for o in imported][:80]
    run.payload["imported_mesh_count"] = len(imported)
    run.payload["imported_parents"] = sorted(set(
        (o.parent.name if o.parent else None) for o in imported), key=str)[:20]
    candidates = []
    for o in sorted(imported, key=lambda x: -len(x.data.vertices))[:8]:
        _lo, _hi = bbox_world([o])
        candidates.append({"name": o.name, "verts": len(o.data.vertices),
                           "z_cm": round(_hi[2] - _lo[2], 2)})
    run.payload["height_candidates"] = candidates
    mesh_dims = []
    for o in imported:
        _lo, _hi = bbox_world([o])
        mesh_dims.append({"name": o.name, "verts": len(o.data.vertices),
                          "dim": [round(_hi[i] - _lo[i], 1) for i in range(3)],
                          "center": [round((_lo[i] + _hi[i]) * 0.5, 1) for i in range(3)]})
    run.payload["mesh_dimensions"] = mesh_dims

    pre_lo, pre_hi = bbox_world(imported)
    run.payload["bbox_before"] = {"min": [round(v, 3) for v in pre_lo],
                                  "max": [round(v, 3) for v in pre_hi],
                                  "dim": dims(pre_lo, pre_hi)}
    # 变换只施加到导入层级里没有父物体的根；MMD 常见「组002」这类 EMPTY 下的
    # 子网格会自动跟随。只对 MESH 做变换会漏掉这些子网格，导致并排失败。
    roots = [o for o in imported_all if o.parent is None]
    run.check("import_roots", len(roots) > 0, "%d roots" % len(roots))

    # 身高基准：--height > --height-object > 顶点数最多的网格。MMD 合并网格常含
    # 离群散件，默认不一定准；报告给出 height_candidates 供复核/改显式参数。
    main_mesh = max(imported, key=lambda o: len(o.data.vertices))
    if args.get("height"):
        src_height = float(args["height"])
        height_ref = "--height=%.2f cm" % src_height
    elif args.get("height-object"):
        want = str(args["height-object"])
        hm = next((o for o in imported if o.name == want), None)
        if hm is None:
            run.fail("--height-object 不在导入网格中: %s；候选见 height_candidates" % want)
        main_mesh = hm
        _lo, _hi = bbox_world([hm])
        src_height = _hi[2] - _lo[2]
        height_ref = hm.name
    else:
        _lo, _hi = bbox_world([main_mesh])
        src_height = _hi[2] - _lo[2]
        height_ref = main_mesh.name
    factor = ref_height / max(1e-6, src_height)
    # 贴地/并排必须锚定主体网格：合并 bbox 的最低点常是离群散件，
    # 用它会把整个人物抬到半空（Tully 实测人物飘到画面右上角）。
    mm_lo, mm_hi = bbox_world([main_mesh])
    mm_lo_s = [factor * v for v in mm_lo]
    mm_hi_s = [factor * v for v in mm_hi]
    dx = (ref_hi[0] + gap) - mm_lo_s[0]
    dy = 0.5 * (ref_lo[1] + ref_hi[1]) - 0.5 * (mm_lo_s[1] + mm_hi_s[1])
    dz = ref_lo[2] - mm_lo_s[2]
    shift = Vector((dx, dy, dz))
    xform = Matrix.Translation(shift) @ Matrix.Scale(factor, 4)
    for o in roots:
        o.matrix_world = xform @ o.matrix_world
    bpy.context.view_layer.update()
    post_lo, post_hi = bbox_world(imported)
    post_m_lo, post_m_hi = bbox_world([main_mesh])
    main_height = post_m_hi[2] - post_m_lo[2]
    run.payload["normalize"] = {
        "height_reference": height_ref,
        "src_height_cm": round(src_height, 3),
        "scale_factor": round(factor, 6),
        "shift_cm": [round(v, 3) for v in shift],
        "roots": [o.name for o in roots][:20],
        "scale_not_applied": True,
        "bbox_after": {"min": [round(v, 3) for v in post_lo],
                       "max": [round(v, 3) for v in post_hi],
                       "dim": dims(post_lo, post_hi)},
        "height_ref_mesh_height_cm": round(main_height, 3),
    }
    # 合并 bbox 常被离群散件拉大（Tully 实测 484 cm），只作信息记录；
    # 身高判据锚定「身高基准网格」，同时也能证明统一变换确实生效。
    run.payload["merged_bbox_height_cm"] = round(post_hi[2] - post_lo[2], 3)
    run.check("aligned_height", abs(main_height / ref_height - 1.0) < 0.02,
              "身高基准网格 %.2f / 标准 %.2f cm" % (main_height, ref_height))
    run.check("aligned_ground_and_side_by_side",
              abs(post_m_lo[2] - ref_lo[2]) < 1.0 and post_m_lo[0] > ref_hi[0],
              "主体 zmin=%.2f xmin=%.2f ref_xmax=%.2f"
              % (post_m_lo[2], post_m_lo[0], ref_hi[0]))

    # ---- 并排渲染：只保留标准模型 + 角色网格，隐藏 custom shapes / 背景板 / 平板 ----
    keep = set(imported) | {ref_mesh}
    hidden = {}
    for o in bpy.data.objects:
        if o.type == 'MESH' and o not in keep:
            hidden[o.name] = o.hide_render
            o.hide_render = True
    bpy.context.view_layer.update()
    run.check("render_others_hidden",
              all(bpy.data.objects[n].hide_render for n in hidden),
              "%d meshes hidden" % len(hidden))
    run.payload["render_hidden_count"] = len(hidden)
    # 取景只锚定标准模型 + 身高基准网格：MMD 合并网格的离群散件会把相机
    # 拉得过远，两个人物反而小到看不清。
    focus_lo, focus_hi = bbox_world([ref_mesh, main_mesh])
    run.payload["focus_bbox"] = {"min": [round(v, 2) for v in focus_lo],
                                 "max": [round(v, 2) for v in focus_hi]}
    center = [(focus_lo[i] + focus_hi[i]) * 0.5 for i in range(3)]
    width, height = focus_hi[0] - focus_lo[0], focus_hi[2] - focus_lo[2]
    cam = setup_camera(bpy.context.scene, center, width, height)
    render_view(run, bpy.context.scene, cam, png_front, center, width, "front")
    render_view(run, bpy.context.scene, cam, png_threeq, center, width, "threeq")
    for name, old in hidden.items():
        bpy.data.objects[name].hide_render = old
    run.artifact(png_front, "front_png")
    run.artifact(png_threeq, "threeq_png")

    rig_checks, rig_detail = structure_checks(imported, ref_arm, ref_lo, ref_hi)
    rig_ok = all(rig_checks.values())
    run.payload["rig_verdict"] = "PASS" if rig_ok else "FAIL"
    run.payload["rig_checks"] = rig_checks
    run.payload["rig_detail"] = rig_detail
    run.payload["allow_unbound"] = bool(args.get("allow-unbound"))
    run.payload["out"] = out_blend

    bpy.context.preferences.filepaths.save_version = 0
    run.op(bpy.ops.wm.save_as_mainfile(filepath=out_blend), "save_scene")
    run.artifact(out_blend, "out_blend")

    exempt = bool(args.get("allow-unbound"))
    if exempt:
        # 显式豁免必须写进报告本身，不能只改退出码：否则 checks 里全是 PASS
        # 而 rig_verdict=FAIL，会变成「看起来通过」的假象。
        run.payload["scope"] = "import+align+render+save（Rig 结论显式豁免，不参与 verdict）"
        run.payload["checks"]["rig_exemption_declared"] = "PASS"
        run.payload["check_details"]["rig_exemption_declared"] = (
            "RIG=%s，已由 --allow-unbound 排除；结论见 rig_verdict / rig_checks"
            % run.payload["rig_verdict"])
    else:
        for k, v in rig_checks.items():
            run.payload["checks"]["rig_" + k] = "PASS" if v else "FAIL"
    overall = rig_ok or exempt
    print("[RIGCHECK] IMPORT=PASS RIG=%s EXEMPT=%s meshes=%d factor=%.4f out=%s report=%s"
          % (run.payload["rig_verdict"], exempt, len(imported), factor, out_blend, report))
    run.finish(overall, "RIG=%s（%s）；并排场景/对照图/报告均已落盘"
               % (run.payload["rig_verdict"],
                  "显式豁免" if exempt and not rig_ok else "标准骨架对照检查"))


main()

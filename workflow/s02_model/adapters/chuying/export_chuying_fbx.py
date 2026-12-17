# -*- coding: utf-8 -*-
"""把《最初的声音》Blender 工程的初音模型 + 舞蹈动作导出成 UE 可导入的 FBX。

与 Assets/mmd 的 PMX/VMD 管线不同: 本工程是 Rigify 绑定的原生 Blender MV,
骨架 636 骨(264 根 deform), 舞蹈曲线打在 FK/IK 控制骨上, 由 608 个 pose
约束驱动。因此动画 FBX 必须 bake 求值后的姿势, 才能把动作落到导出的 DEF 骨上。

产物 (<outdir>/, 默认 Assets/mv/pro/lib/char/SourMiku/):
  SourMiku_Model.fbx                  模型(骨架 + Body + Face, 贴图内嵌)
  SourMiku_Dance_<start>-<end>.fbx 舞蹈动画(bake 后的骨骼曲线)
  textures/                           贴图副本(UE 手动导入时用)
  ue_import_manifest.json             骨架/帧范围/UE 导入参数清单(调试副产物)
  handoff_manifest.json               权威 handoff v1 清单(UE 生产只读此文件)
  handoff.meta.json                   导出者/时间/指纹等追溯信息

运行 (先关 GUI Blender):
  blender.exe -b "Assets/mv/最初的声音_5.2.blend" ^
    --python "Scripts/MV/workflow/s02_model/adapters/chuying/export_chuying_fbx.py" -- [--full] [--dry-run]

常用选项:
  --outdir DIR       输出目录
  --frame-start N    起始帧 (默认 60)
  --frame-end N      结束帧 (默认 359 = 10 秒测试段; 0 = 场景全长)
  --full             等价于 --frame-end 5516 (整支舞 5457 帧, 很慢)
  --all-bones        导出全部 636 骨(默认只导 264 根 deform 骨)
  --facial           额外导出表情 FBX (UE 对 FBX morph 动画支持有限, 默认关)
  --simplify F       动画曲线简化因子 (0 = 不简化)
  --no-embed         模型 FBX 不内嵌贴图(只放 textures/ 副本)
  --force            覆盖已存在的产物
  --dry-run          只打印计划, 不写文件

报告: Saved/MV/Log/<YYYYMMDD>/ChuyingFBXExport_result.txt
"""
import argparse
import contextlib
import json
import os
import shutil
import sys
import time

import bpy

_HERE = os.path.dirname(os.path.abspath(__file__))          # .../Scripts/MV/workflow/s02_model/adapters/chuying
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import fbx_contract  # noqa: E402  UE FBX 契约单一事实源
FBX_UE_READY = True   # doctor 用 AST 读这个字面量常量
# 导出隔离验证（纯标准库，不依赖 bpy）
from rig import export_isolation  # noqa: E402
_SETUP = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(_HERE))))                              # .../Scripts/MV
# 统一报告契约（envelope: 指纹 / epoch / 完整运行 / verdict）
import mv_report  # noqa: E402
_ROOT = os.path.dirname(_SETUP)             # .../VirtualStudio
if _SETUP not in sys.path:
    sys.path.insert(0, _SETUP)
from dcc_blender.write_handoff import write_handoff  # noqa: E402

ARM_NAME = "SourMiku_Rigging"
MESH_NAMES = ("Body", "Face")
ACTION_NAME = "最初的声音"
DEFAULT_OUT = os.path.join(_ROOT, "Assets", "mv", "pro", "lib", "char", "SourMiku")
TEXTURE_SRC = os.path.join(_ROOT, "Assets", "mv", "pro", "lib", "char", "SourMiku", "textures")
LOG_LINES = []


def log(msg):
    LOG_LINES.append(str(msg))
    print("[MVFBX] %s" % msg)


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--outdir", default=DEFAULT_OUT)
    p.add_argument("--frame-start", type=int, default=60)
    p.add_argument("--frame-end", type=int, default=359)
    p.add_argument("--full", action="store_true")
    p.add_argument("--all-bones", action="store_true")
    p.add_argument("--facial", action="store_true")
    p.add_argument("--simplify", type=float, default=0.0)
    p.add_argument("--no-embed", action="store_true")
    p.add_argument("--force", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    a = p.parse_args(argv)
    if a.full:
        a.frame_end = 0
    return a


def find_objects():
    arm = bpy.data.objects.get(ARM_NAME)
    if arm is None or arm.type != "ARMATURE":
        raise RuntimeError("找不到骨架 %s" % ARM_NAME)
    meshes = []
    for n in MESH_NAMES:
        o = bpy.data.objects.get(n)
        if o is None or o.type != "MESH":
            raise RuntimeError("找不到角色网格 %s" % n)
        meshes.append(o)
    return arm, meshes


def want(path, args):
    if os.path.isfile(path) and not args.force:
        log("SKIP 已存在 (--force 可覆盖): %s" % path)
        return False
    return True


def check_product(path):
    if not os.path.isfile(path) or os.path.getsize(path) < 1024:
        raise RuntimeError("FBX 产物异常: %s" % path)
    log("OK %s (%.2f MB)" % (os.path.basename(path), os.path.getsize(path) / 1048576.0))


@contextlib.contextmanager
def export_context(objs, args):
    """只选中骨架 + 两个角色网格, 临时取消隐藏, 还原后不污染 .blend。"""
    saved = {o.name: (o.hide_get(), o.hide_render) for o in objs}
    scene = bpy.context.scene
    old_range = (scene.frame_start, scene.frame_end)
    try:
        for o in bpy.context.selected_objects:
            o.select_set(False)
        for o in objs:
            o.hide_set(False)
            o.hide_render = False
            o.select_set(True)
        bpy.context.view_layer.objects.active = objs[0]
        yield
    finally:
        for o in objs:
            h, hr = saved.get(o.name, (False, False))
            o.hide_set(h)
            o.hide_render = hr
        scene.frame_start, scene.frame_end = old_range


def fbx_kwargs(args, path, bake_anim, embed):
    return fbx_contract.apply(dict(
        filepath=path, check_existing=False,
        use_selection=True,
        object_types={"ARMATURE", "MESH"},
        global_scale=1.0,
        apply_unit_scale=True,
        apply_scale_options="FBX_SCALE_NONE",
        use_space_transform=True, bake_space_transform=False,
        axis_forward="-Y", axis_up="Z",
        use_mesh_modifiers=False,       # 不应用 SUBSURF / GN / Alembic 代理
        mesh_smooth_type="FACE",
        use_tspace=True,
        add_leaf_bones=False,
        use_armature_deform_only=not args.all_bones,
        primary_bone_axis="Y", secondary_bone_axis="X",
        bake_anim=bake_anim,
        bake_anim_use_all_bones=True,  # 采样求值后的 DEF 骨(约束结果)
        bake_anim_use_nla_strips=False,
        bake_anim_use_all_actions=False,
        bake_anim_force_startend_keying=False,
        bake_anim_step=1.0,
        bake_anim_simplify_factor=args.simplify,
        path_mode="COPY" if embed else "RELATIVE",
        embed_textures=embed,
        use_custom_props=False,
        use_metadata=False,
    ))


def call_export(kw):
    # 契约在最终调用点再强制一次；不再静默降级 use_tspace=False（假成功）。
    kw = fbx_contract.apply(kw)
    return bpy.ops.export_scene.fbx(**kw)


def verify_shared_textures():
    """贴图只在 role/SourMiku/textures 保存一份，FBX 已内嵌，不再复制到导出目录。"""
    if not os.path.isdir(TEXTURE_SRC):
        raise RuntimeError("共享贴图目录不存在: %s" % TEXTURE_SRC)
    n = sum(1 for f in os.listdir(TEXTURE_SRC)
            if os.path.isfile(os.path.join(TEXTURE_SRC, f)))
    if n == 0:
        raise RuntimeError("共享贴图目录为空: %s" % TEXTURE_SRC)
    log("textures: 共用 %s (%d 个文件)，不复制到导出目录" % (TEXTURE_SRC, n))
    return n


def write_manifest(args, outdir, arm, meshes, frames, files):
    bones = list(arm.data.bones)
    deform = [b for b in bones if b.use_deform]
    all_dances = sorted(f for f in os.listdir(outdir)
                        if f.startswith("SourMiku_Dance_") and f.endswith(".fbx"))
    data = {
        "generator": "Scripts/MV/workflow/s02_model/adapters/chuying/export_chuying_fbx.py",
        "source_blend": bpy.data.filepath,
        "model_dir": os.path.relpath(
            outdir, os.path.join(_ROOT, "Assets", "mv", "pro", "lib", "char")
        ).replace(os.sep, "/"),
        "texture_dir": "lib/char/SourMiku/textures",
        "source_type": "Blender native Rigify MV (not PMX/VMD)",
        "fps": bpy.context.scene.render.fps / bpy.context.scene.render.fps_base,
        "frame_start": frames[0], "frame_end": frames[1],
        "deform_bones_only": not args.all_bones,
        "ue_import": {
            "route": "FBX (native UE import, no MMD/VRM plugin needed)",
            "axis_forward": "-Y", "axis_up": "Z",
            "global_scale": 1.0, "unit": "Blender METRIC -> UE centimeters",
            "add_leaf_bones": False,
            "import_animations": True,
            "skeleton": "先导入 model_fbx 让 UE 新建 Skeleton; 再导入 animation_fbx 时在 FbxImportUI.skeleton 指定该 Skeleton, 并勾选 Import Animations",
            "deform_only_note": "Rigify 636 骨默认只导 264 根 DEF 骨; 舞蹈曲线打在 FK/IK 控制骨上, 已在 FBX 里 bake 成 DEF 骨姿势, 不要再拿源 Blender 工程里的控制骨动作去对齐",
            "morph_targets": "Face 有 132 个 shape key; UE 5.8 的 FBX 导入器不产 Morph Target, --facial 产物只作参考",
            "textures": "贴图统一在 textures/ (role/SourMiku/textures), 不随 FBX 复制; 模型 FBX 已内嵌贴图, 若 UE 里材质丢图可手动指定该目录",
            "note": "模型与动画 FBX 使用同一套导出参数与骨骼名, 请成套使用",
        },
        "models": [{
            "root": os.path.splitext(files["model_fbx"])[0],
            "armature": arm.name,
            "mesh": [m.name for m in meshes],
            "bone_count": len(deform) if not args.all_bones else len(bones),
            "source_bone_count": len(bones),
            "pose_constraint_count": sum(len(pb.constraints) for pb in arm.pose.bones),
            "morph_count": sum(len(m.data.shape_keys.key_blocks)
                               for m in meshes if m.data.shape_keys),
            "material_count": sum(len(m.data.materials) for m in meshes),
            "bone_action": ACTION_NAME,
            "files": files,
        }],
        "available_animation_fbx": all_dances,
    }
    path = os.path.join(outdir, "ue_import_manifest.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    log("manifest -> %s" % path)
    return path


def main():
    args = parse_args()
    scene = bpy.context.scene
    arm, meshes = find_objects()
    objs = [arm] + meshes
    start = args.frame_start
    end = args.frame_end if args.frame_end > 0 else scene.frame_end
    if end <= start:
        raise RuntimeError("帧范围无效: %d-%d" % (start, end))

    # 导出前快照（导出隔离验证）
    pre_snap = export_isolation.snapshot(scene, active_name=ARM_NAME)

    act = bpy.data.actions.get(ACTION_NAME)
    if act is None:
        raise RuntimeError("找不到舞蹈 Action: %s" % ACTION_NAME)
    if not arm.animation_data or arm.animation_data.action != act:
        raise RuntimeError("骨架未挂载舞蹈 Action %s" % ACTION_NAME)

    bones = list(arm.data.bones)
    n_bones = len(bones) if args.all_bones else sum(1 for b in bones if b.use_deform)
    model_fbx = "SourMiku_Model.fbx"
    dance_fbx = "SourMiku_Dance_%04d-%04d.fbx" % (start, end)
    facial_fbx = "最初的声音_Facial_%04d-%04d.fbx" % (start, end)
    outdir = os.path.abspath(args.outdir)

    log("=" * 64)
    log("blend       : %s" % bpy.data.filepath)
    log("outdir      : %s" % outdir)
    log("objects     : %s" % [o.name for o in objs])
    log("bones       : %d / %d (deform-only=%s)" %
        (n_bones, len(bones), not args.all_bones))
    log("action      : %s  range=%s" % (ACTION_NAME, tuple(act.frame_range)))
    log("frames      : %d-%d (%d frames @ %g fps = %.1fs)" %
        (start, end, end - start + 1, scene.render.fps / scene.render.fps_base,
         (end - start + 1) / (scene.render.fps / scene.render.fps_base)))
    log("files       : %s, %s%s" % (model_fbx, dance_fbx, ", " + facial_fbx if args.facial else ""))
    if args.dry_run:
        log("DRY-RUN: 不写任何文件")
        return

    os.makedirs(outdir, exist_ok=True)
    scene.frame_start, scene.frame_end = start, end

    # 1) 模型 FBX (无动画, 贴图内嵌)
    p_model = os.path.join(outdir, model_fbx)
    if want(p_model, args):
        with export_context(objs, args):
            call_export(fbx_kwargs(args, p_model, False, not args.no_embed))
        check_product(p_model)

    # 2) 舞蹈 FBX (bake 求值后的 DEF 骨姿势)
    p_dance = os.path.join(outdir, dance_fbx)
    if want(p_dance, args):
        # 只烘焙骨骼: 静音 Face 的 shape key drivers + 临时摘掉表情 Action
        face_sk = meshes[1].data.shape_keys
        saved_drivers, saved_action = [], None
        try:
            if face_sk and face_sk.animation_data:
                saved_action = face_sk.animation_data.action
                face_sk.animation_data.action = None
                for fc in face_sk.animation_data.drivers:
                    saved_drivers.append((fc, fc.mute))
                    fc.mute = True
            bpy.context.view_layer.update()
            with export_context(objs, args):
                call_export(fbx_kwargs(args, p_dance, True, False))
        finally:
            for fc, was in saved_drivers:
                fc.mute = was
            if face_sk and face_sk.animation_data:
                face_sk.animation_data.action = saved_action
            bpy.context.view_layer.update()
        check_product(p_dance)

    # 3) 可选表情 FBX
    p_facial = os.path.join(outdir, facial_fbx)
    if args.facial and want(p_facial, args):
        log("WARN: 表情 FBX 仅供参考, UE 5.8 的 FBX 导入器通常不产 Morph Target")
        with export_context(objs, args):
            call_export(fbx_kwargs(args, p_facial, True, False))
        check_product(p_facial)

    verify_shared_textures()
    files = {"model_fbx": model_fbx, "animation_fbx": dance_fbx}
    if args.facial:
        files["facial_anim_fbx"] = facial_fbx
    write_manifest(args, outdir, arm, meshes, (start, end), files)

    # 权威交接包：私有 manifest 仅作调试副产物，UE 生产只读 handoff v1。
    handoff_dir = "/Game/Characters/SourMiku"
    handoff_model = os.path.splitext(files["model_fbx"])[0]
    handoff_skeleton = handoff_model + "_Skeleton"
    handoff_anims = {"dance": os.path.join(outdir, files["animation_fbx"])}
    if "facial_anim_fbx" in files:
        handoff_anims["expression"] = os.path.join(
            outdir, files["facial_anim_fbx"])
    handoff_textures = tuple(
        os.path.join(TEXTURE_SRC, n) for n in sorted(os.listdir(TEXTURE_SRC))
        if os.path.isfile(os.path.join(TEXTURE_SRC, n)))
    handoff_path = os.path.join(outdir, "handoff_manifest.json")
    write_handoff(
        handoff_path,
        "%s/%s" % (handoff_dir, handoff_model),
        os.path.join(outdir, files["model_fbx"]),
        skeleton_asset="%s/%s" % (handoff_dir, handoff_skeleton),
        skeleton_name=handoff_skeleton,
        anim_fbx_by_id=handoff_anims,
        textures=handoff_textures,
        morph_import=False,
        exporter="export_chuying_fbx.py",
        source_files=[bpy.data.filepath,
                      os.path.join(outdir, files["model_fbx"]),
                      os.path.join(outdir, files["animation_fbx"])],
    )
    log("authoritative handoff -> %s" % handoff_path)

    # 导出后验证：场景未被改动 + 产物完整性
    export_isolation.assert_unchanged(pre_snap, scene, active_name=ARM_NAME)
    for fname in files.values():
        fpath = os.path.join(outdir, fname)
        if os.path.isfile(fpath):
            export_isolation.verify_artifact(fpath)

    log("DONE")
    return {
        "blend": bpy.data.filepath,
        "outdir": outdir,
        "frames": [start, end],
        "files": {k: v for k, v in files.items()
                  if os.path.isfile(os.path.join(outdir, v))},
        "bone_count": sum(1 for b in bones if b.use_deform)
        if not args.all_bones else len(bones),
        "deform_only": not args.all_bones,
    }


if __name__ == "__main__":
    t0 = time.time()
    _failed = False
    _payload = None
    try:
        _payload = main()
    except Exception as e:
        import traceback
        _failed = True
        log("ERROR: %r" % e)
        LOG_LINES.append(traceback.format_exc())
    finally:
        log("elapsed %.1fs" % (time.time() - t0))
        import mv_log
        out = mv_log.report_path("ChuyingFBXExport_result.txt")
        with open(out, "w", encoding="utf-8") as f:
            f.write("\n".join(LOG_LINES) + "\n")
        print("[MVFBX] report -> %s" % out)
        # 统一报告契约：envelope JSON（指纹 / epoch / run_complete / verdict）
        # 与旧 .txt 并存；.txt 保留供人读，.json 供验收消费。
        jout = out[:-4] + ".json"
        if _failed:
            mv_report.write_report(
                jout, {"error_lines": LOG_LINES[-5:]},
                generator="export_chuying_fbx.py",
                verdict=mv_report.VERDICT_FAIL,
                counts={"FAIL": 1}, run_complete=False,
                sources=[bpy.data.filepath] if bpy.data.filepath else [])
        else:
            mv_report.write_report(
                jout, _payload or {},
                generator="export_chuying_fbx.py",
                verdict=mv_report.VERDICT_PASS,
                counts={"PASS": len((_payload or {}).get("files", {}))},
                sources=[bpy.data.filepath] if bpy.data.filepath else [])
        print("[MVFBX] envelope -> %s" % jout)
    # 契约要求 use_tspace=True 且不再静默降级；导出异常必须让上游流水线看到失败
    if _failed:
        sys.exit(1)

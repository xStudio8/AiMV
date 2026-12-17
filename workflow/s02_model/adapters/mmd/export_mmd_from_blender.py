# -*- coding: utf-8 -*-
"""
Blender 无头批量导出 MMD 素材 (PMX / VMD / UE 向 FBX) -> Assets/mmd/pmx/<模型名>-fbx/

模型与舞蹈解耦: 本脚本只负责把 Blender 工程里的"模型"和"动作"导出成
UE 侧可导入的素材, 不关心 UE 里用哪个模型配哪支舞。

两条 UE 导入路线, 一次跑完都给齐:
  A. 插件路线: PMX + 骨骼/表情 VMD (VRM4U / MMD 导入器)
  B. 原生路线: 修复好的模型 FBX + 从 VMD Action 烘焙的 FBX 动画
               (Content Browser 直接 Import, 无需 MMD 插件)
     · 模型 FBX 会修好: 失效贴图路径、mmd_tools 专用材质节点(重建 Principled
       + Base Color/Alpha 贴图)、隐藏的 armature、SOLIDIFY/UV_WARP 修改器、
       多出来的 mmd_bind 辅助骨架、FBX 默认追加的 leaf bones
     · 动画 FBX 与模型 FBX 用同一套导出参数/骨骼名, UE 导入时选同一个 Skeleton

产物按模型分目录(一个模型一个文件夹), <outdir>/<模型名>/ 内平铺:
  <模型>.pmx                 插件路线模型 + 同目录 tex/toon/spa/ 贴图
  <骨骼Action>.vmd          骨骼 VMD
  <表情Action>.vmd          表情 VMD
  <模型>.fbx                 修复后的骨架网格, 贴图内嵌
  <骨骼Action>_anim.fbx      完整动画(骨骼 + 表情), UE 推荐导入这一个
  <表情Action>_anim.fbx      仅表情动画(可选叠加层)
  ue_import_manifest.json    骨架/材质/帧范围/UE 导入参数清单(调试副产物)
  handoff_manifest.json      权威 handoff v1 清单(UE 生产只读此文件)
  handoff.meta.json          导出者/时间/指纹等追溯信息

重要(实测 mmd_tools 5.2):
  · export_pmx.poll 要求 active_object 同时在 selected_objects 中, 且能找到模型根
  · export_vmd 若 active = ROOT, 会取 morph_slider.placeholder 作为表情网格,
    而该 placeholder 往往没有表情 Action -> 表情丢失
    因此骨骼 VMD 与表情 VMD 必须分别以 armature / mesh 为 active 导出
  · PMX 与 VMD 的 scale 必须一致(默认 12.5), 否则动作位移会错

运行(先关闭 GUI Blender; blend 由 -b 传入):
  "D:\\tool\\game\\Blender\\blender.exe" -b "D:\\Unreal\\VirtualStudio\\Assets\\mmd.blend" ^
    --python "D:\\Unreal\\VirtualStudio\\Scripts\\MV\\blender\\export_mmd_from_blender.py" ^
    -- --outdir "D:\\Unreal\\VirtualStudio\\Assets\\mmd\\pmx"

常用选项:
  --dry-run            只打印计划, 不写任何文件(建议先跑一次)
  --force              覆盖已存在的产物(默认跳过, 保护现有素材)
  --frame-end 6426     裁到《彩虹节拍》214.2s@30fps; 0 = 用场景全长(7627)
  --bone-action NAME   强制指定骨骼 Action; "auto" = 用 armature 当前挂载的
  --facial-action NAME 强制指定表情 Action; "auto" = 用 mesh.shape_keys 当前挂载的
  --skip-pmx / --skip-vmd / --skip-fbx
  --fbx-frame-end N    FBX 动画帧范围(0 = 跟随 --frame-end); 首次验证建议 120
  --fbx-simplify F     FBX 动画曲线简化(0 = 不简化, 全量导出慢时可给 0.1)
  --fbx-scale F        FBX global_scale(默认 1.0; 场景是米制, UE 得到 cm)
  --fbx-no-embed       不把贴图内嵌进 FBX(改用相对路径引用)
  --texture-dir DIR    追加贴图搜索根目录(可多次; 默认 Assets/mmd/pmx)
  --no-fix-textures    关闭贴图路径自动修复
结果报告: Saved/MV/Log/<YYYYMMDD>/MMDExport_result.txt, 日志前缀 [MMDExport]
导入清单: <outdir>/ue_import_manifest.json (骨架/材质/帧范围/UE 导入要点)

贴图路径修复(重要):
  mmd.blend 里的贴图是外部文件, 原路径含 "..\\.." 且已失效(指向不存在的
  Assets/LanRuo/), 真实贴图在 Assets/mmd/pmx/LanRuo/{tex,toon,spa}/。
  脚本按 "父目录名/文件名" 在搜索根下重建索引并修复 image.filepath(仅内存,
  不保存 blend), 这样 mmd_tools 导 PMX 时才能正确引用/复制贴图。
"""

import argparse
import contextlib
import json
import os
import sys
import traceback

import bpy

# 复用工程级的日志目录工具(纯 stdlib, Blender 里也能 import)
# 自举: mmd→adapters→s02_model→workflow→Scripts/MV (5 层 dirname)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))))
from mv_log import report_path  # noqa: E402
from dcc_blender.write_handoff import write_handoff  # noqa: E402

# UE FBX 契约单一事实源（同目录 fbx_export_contract.json / fbx_contract.py）
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fbx_contract  # noqa: E402
FBX_UE_READY = True   # doctor 用 AST 读这个字面量常量
# 导出隔离验证（纯标准库，不依赖 bpy）
from rig import export_isolation  # noqa: E402，注释/字符串冒充不算
# 统一报告契约（envelope: 指纹 / epoch / 完整运行 / verdict）
import mv_report  # noqa: E402

# ============ 配置区：默认适配 Assets/mmd.blend ============
# 工程根按 __file__ 上溯, 不写死盘符 (doctor 会静态扫描这两条路径字面量)。
# 自举: mmd→adapters→s02_model→workflow→Scripts/MV→Scripts→工程根 (7 层 dirname)
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))))))
CONFIG = {
    # 模型源在 Assets/mmd/pmx/<模型>/, VMD 源在 Assets/mmd/vmd/; 导出产物放 <outdir>/<模型名>-fbx/
    "OUT_DIR": os.path.join(PROJECT_ROOT, "Assets", "mmd", "pmx"),
    "MODEL_ROOT": None,          # None = 自动发现所有 mmd_type == 'ROOT' 的对象
    "SCALE": 12.5,               # PMX 与 VMD 必须相同(mmd_tools 默认)
    "FRAME_START": 1,
    "FRAME_END": 6426,           # 214.2s @30fps; 0 = 用场景 frame_end
    "FPS": 30.0,                 # 动画数据帧率契约: VMD 按 30fps 编排,
                                 # FBX 导出器用场景 fps 换算时间轴, 必须 30 否则
                                 # UE 侧播放变速 (历史 manifest fps=24 的根因)
    "BONE_ACTION": "auto",       # "auto" 或具体 Action 名
    "FACIAL_ACTION": "auto",
    "COPY_TEXTURES_MODE": "SKIP_EXISTING",  # NONE / SKIP_EXISTING / OVERWRITE
    # 贴图路径失效时的搜索根(按 父目录名/文件名 匹配)
    "TEXTURE_SEARCH_ROOTS": [os.path.join(PROJECT_ROOT, "Assets", "mmd", "pmx")],
    "FIX_TEXTURES": True,
    "LOG_NAME": "MMDExport_result.txt",   # 落到 Saved/MV/Log/<YYYYMMDD>/
    # ---- UE 向 FBX ----
    "FBX_AXIS_FORWARD": "-Y",    # UE: X 前 / Z 上, Blender 用 -Y 前
    "FBX_AXIS_UP": "Z",
    "FBX_GLOBAL_SCALE": 1.0,     # 场景米制 -> FBX/UE 厘米
    "FBX_EMBED_TEXTURES": True,  # 贴图内嵌进模型 FBX, 产物自包含
    "FBX_SIMPLIFY": 0.02,       # 曲线简化容差; 0 = 不简化(最忠实, 全量约 470MB)
    "FBX_FRAME_END": 0,         # 0 = 跟随 FRAME_END
    "MANIFEST_NAME": "ue_import_manifest.json",
}
# ==========================================================

DETAIL = []
RESULTS = []
LOG_PREFIX = "[MMDExport]"


def log(msg):
    line = str(msg)
    DETAIL.append(line)
    print("%s %s" % (LOG_PREFIX, line))


def step(name):
    def deco(fn):
        def wrapped(*a, **kw):
            try:
                r = fn(*a, **kw)
                RESULTS.append((name, True, "OK"))
                return r
            except Exception as e:
                log("STEP FAILED: %s -> %s" % (name, e))
                traceback.print_exc()
                RESULTS.append((name, False, str(e)))
                return None
        return wrapped
    return deco


def cli_args():
    argv = sys.argv
    return argv[argv.index("--") + 1:] if "--" in argv else []


def parse_args():
    p = argparse.ArgumentParser(description="Headless MMD PMX/VMD/FBX exporter")
    p.add_argument("--outdir", default=CONFIG["OUT_DIR"])
    p.add_argument("--model-root", default=CONFIG["MODEL_ROOT"])
    p.add_argument("--scale", type=float, default=CONFIG["SCALE"])
    p.add_argument("--frame-start", type=int, default=CONFIG["FRAME_START"])
    p.add_argument("--frame-end", type=int, default=CONFIG["FRAME_END"])
    p.add_argument("--fps", type=float, default=CONFIG["FPS"],
                   help="动画帧率契约 (默认 30; 必须与 UE 管线编排一致)")
    p.add_argument("--bone-action", default=CONFIG["BONE_ACTION"])
    p.add_argument("--facial-action", default=CONFIG["FACIAL_ACTION"])
    p.add_argument("--skip-pmx", action="store_true")
    p.add_argument("--skip-vmd", action="store_true")
    p.add_argument("--skip-fbx", action="store_true")
    p.add_argument("--fbx-frame-end", type=int, default=CONFIG["FBX_FRAME_END"])
    p.add_argument("--fbx-simplify", type=float, default=CONFIG["FBX_SIMPLIFY"])
    p.add_argument("--fbx-scale", type=float, default=CONFIG["FBX_GLOBAL_SCALE"])
    p.add_argument("--fbx-no-embed", action="store_true")
    p.add_argument("--force", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--texture-dir", action="append", default=[])
    p.add_argument("--no-fix-textures", action="store_true")
    return p.parse_args(cli_args())


# ---------------- 场景探查 ----------------
def mmd_type(obj):
    try:
        return obj.mmd_type
    except Exception:
        return "NONE"


def find_roots(only=None):
    roots = [o for o in bpy.data.objects if mmd_type(o) == "ROOT"]
    if only:
        roots = [o for o in roots if o.name == only]
        if not roots:
            raise RuntimeError("找不到指定的模型根 --model-root=%s" % only)
    if not roots:
        raise RuntimeError("场景里没有 MMD 模型根(mmd_type=ROOT), 请确认已导入 MMD 模型")
    return roots


def subtree(root):
    out = [root]

    def walk(o):
        for c in o.children:
            out.append(c)
            walk(c)
    walk(root)
    return out


def find_parts(root):
    """返回 (armature, mesh_with_shape_keys); 排除 mmd_tools 的 placeholder。

    无表情 shape key 的模型(道具 / 部分游戏提取模型)也必须选出主网格:
    旧逻辑只筛带 shape_keys 的 mesh, 这类模型会得到 mesh=None, 而
    fbx_context 用 use_selection 只选中骨架 -> 导出的 FBX 是空模型。
    因此优先取「带表情且顶点最多」的网格, 没有则回退「顶点最多的非空网格」。
    """
    members = [o for o in subtree(root) if mmd_type(o) != "PLACEHOLDER"]
    arms = [o for o in members if o.type == "ARMATURE"]
    all_meshes = [o for o in members
                  if o.type == "MESH" and len(o.data.vertices) > 0]
    shaped = [o for o in all_meshes if getattr(o.data, "shape_keys", None)]
    meshes = shaped or all_meshes
    if all_meshes and not shaped:
        log("WARN: 模型 %s 无带 shape_keys 的 mesh, 回退到顶点数最多的网格"
            " (表情 VMD / 表情 FBX 会跳过)" % root.name)
    # mmd_tools 还带 .dummy_armature(10 骨) / .placeholder(0 顶点), 按体量排序
    # 保证选中真正的主骨架与主网格(FBX 导出尤其依赖这一点)
    arms.sort(key=lambda o: len(o.data.bones), reverse=True)
    meshes.sort(key=lambda o: len(o.data.vertices), reverse=True)
    arm = arms[0] if arms else None
    mesh = meshes[0] if meshes else None
    if not arm:
        raise RuntimeError("模型 %s 找不到 armature" % root.name)
    return arm, mesh


def current_action_name(id_block):
    try:
        ad = id_block.animation_data
        return ad.action.name if ad and ad.action else None
    except Exception:
        return None


def resolve_action(spec, id_block, label):
    """spec='auto' -> 用当前挂载; 否则按名字强制挂载"""
    if spec == "auto":
        name = current_action_name(id_block)
        if name:
            log("%s Action(auto): %s" % (label, name))
            return name
        log("WARN: %s 没有挂载 Action, 跳过该 VMD" % label)
        return None
    act = bpy.data.actions.get(spec)
    if not act:
        raise RuntimeError("%s 指定的 Action 不存在: %s" % (label, spec))
    if id_block.animation_data is None:
        id_block.animation_data_create()
    id_block.animation_data.action = act
    log("%s Action(forced): %s" % (label, spec))
    return spec


def select_only(objects, active):
    for o in bpy.data.objects:
        try:
            o.select_set(False)
        except Exception:
            pass
    for o in objects:
        o.select_set(True)
    bpy.context.view_layer.objects.active = active
    bpy.context.view_layer.update()


# ---------------- 贴图路径修复 ----------------
TEX_EXT = (".png", ".jpg", ".jpeg", ".tga", ".bmp", ".dds", ".spa", ".sph")


def build_texture_index(roots):
    """按 (父目录名/文件名) 与 (文件名) 两级建索引, 用于修复失效贴图路径"""
    by_rel, by_name = {}, {}
    for base in roots:
        if not os.path.isdir(base):
            log("WARN: 贴图搜索目录不存在: %s" % base)
            continue
        for dirpath, _, files in os.walk(base):
            parent = os.path.basename(dirpath).lower()
            for fn in files:
                if not fn.lower().endswith(TEX_EXT):
                    continue
                full = os.path.join(dirpath, fn)
                by_rel.setdefault((parent, fn.lower()), []).append(full)
                by_name.setdefault(fn.lower(), []).append(full)
    log("texture index: %d distinct names under %s" % (len(by_name), roots))
    return by_rel, by_name


def fix_texture_paths(roots):
    by_rel, by_name = build_texture_index(roots)
    fixed, missing, ok = [], [], 0
    for im in bpy.data.images:
        if im.source != "FILE" or not im.filepath:
            continue
        raw = bpy.path.abspath(im.filepath)
        norm = os.path.normpath(raw)
        if os.path.isfile(norm):
            ok += 1
            continue
        fn = os.path.basename(norm)
        parent = os.path.basename(os.path.dirname(norm)).lower()
        hit = (by_rel.get((parent, fn.lower())) or by_name.get(fn.lower()) or [])
        if hit:
            im.filepath = hit[0]
            fixed.append("%s -> %s" % (fn, hit[0]))
        else:
            missing.append(fn)
    log("textures: ok=%d fixed=%d missing=%d" % (ok, len(fixed), len(missing)))
    for line in fixed[:10]:
        log("  fixed %s" % line)
    if len(fixed) > 10:
        log("  ... and %d more" % (len(fixed) - 10))
    if missing:
        log("WARN: 以下贴图在搜索根中找不到, 导出的 PMX 可能缺贴图: %s"
            % ", ".join(missing[:12]))
    return len(missing)


def copy_textures(asset_path, force):
    """把修复后的贴图按原父目录布局复制到产物同目录, 让产物自包含。
    mmd_tools 的 copy_textures_mode 在本工程不落地贴图文件, 故这里显式复制。
    目标已存在且大小一致时跳过; 复制失败不在此处定级, 返回失败清单由调用方
    决定 (PMX 路线仅告警; embed_textures=True 的模型 FBX 会升级为步骤失败,
    否则 UE 导入白模只能靠人工发现)。
    返回 [(src, dst, err), ...]"""
    import shutil
    dst_root = os.path.dirname(asset_path)
    copied = skipped = missing = 0
    failed = []
    for im in bpy.data.images:
        if im.source != "FILE" or not im.filepath:
            continue
        src = os.path.normpath(bpy.path.abspath(im.filepath))
        if not os.path.isfile(src):
            missing += 1
            continue
        sub = os.path.basename(os.path.dirname(src))
        dst_dir = os.path.join(dst_root, sub)
        dst = os.path.join(dst_dir, os.path.basename(src))
        if os.path.exists(dst):
            if not force:
                skipped += 1
                continue
            try:
                if os.path.getsize(dst) == os.path.getsize(src):
                    skipped += 1
                    continue
            except OSError:
                skipped += 1
                continue
        try:
            os.makedirs(dst_dir, exist_ok=True)
            shutil.copy2(src, dst)
            copied += 1
        except OSError as e:
            # 实测: --force 覆盖被占用的贴图会抛 WinError 32, 曾让 export PMX 整步失败。
            log("WARN: 贴图复制失败(跳过) %s -> %s : %s" % (src, dst, e))
            skipped += 1
            failed.append((src, dst, str(e)))
    log("textures -> %s : copied=%d skipped=%d missing=%d"
        % (dst_root, copied, skipped, missing))
    return failed


def check_product(path):
    if not os.path.isfile(path):
        raise RuntimeError("导出未产出文件: %s" % path)
    size = os.path.getsize(path)
    if size <= 0:
        raise RuntimeError("导出文件为空: %s" % path)
    log("OK %s (%.1f KB)" % (path, size / 1024.0))
    return size


def want_export(path, args):
    if args.dry_run:
        log("DRY-RUN would export -> %s" % path)
        return False
    if os.path.exists(path) and not args.force:
        log("SKIP (exists, use --force to overwrite): %s" % path)
        return False
    os.makedirs(os.path.dirname(path), exist_ok=True)
    return True


# ---------------- 导出 ----------------
@step("export PMX")
def export_pmx(args, root, path):
    if not want_export(path, args):
        return True
    # poll: active 必须在 selected 中且能找到 root; 只选模型子树, 避免 Camera/Light 混入
    select_only(subtree(root), root)
    bpy.ops.mmd_tools.export_pmx(
        filepath=path,
        check_existing=False,
        scale=args.scale,
        copy_textures_mode=CONFIG["COPY_TEXTURES_MODE"],
        visible_meshes_only=False,
        fix_bone_order=True,
        log_level="INFO",
        save_log=False,
    )
    check_product(path)
    copy_textures(path, args.force)


@step("export VMD")
def export_vmd(args, active_obj, path, label):
    if not want_export(path, args):
        return True
    scene = bpy.context.scene
    old = (scene.frame_start, scene.frame_end)
    end = args.frame_end if args.frame_end > 0 else old[1]
    try:
        scene.frame_start = args.frame_start
        scene.frame_end = end
        # active 必须是 armature 或带 shape_keys 的 mesh(ExportVmd.poll)
        select_only([active_obj], active_obj)
        bpy.ops.mmd_tools.export_vmd(
            filepath=path,
            check_existing=False,
            scale=args.scale,
            use_pose_mode=False,
            use_frame_range=True,
            preserve_curves=False,
            log_level="INFO",
            save_log=False,
        )
        log("%s frames %d-%d" % (label, args.frame_start, end))
        check_product(path)
    finally:
        scene.frame_start, scene.frame_end = old


# ---------------- UE 向 FBX ----------------
def find_base_image(src):
    """mmd_tools 材质的主贴图节点 mmt_base_tex; 退而求其次取第一张 TEX_IMAGE"""
    if src is None or not src.use_nodes:
        return None
    nodes = list(src.node_tree.nodes)
    for n in nodes:
        if n.type == "TEX_IMAGE" and n.image and n.name.startswith("mmt_base_tex"):
            return n.image
    for n in nodes:
        if n.type == "TEX_IMAGE" and n.image:
            return n.image
    return None


def make_fbx_material(src, idx):
    """FBX exporter 只认 Principled BSDF 上挂的贴图。mmd_tools 的 mmd_shader /
    mmt_shading node group 会让导出材质变纯白, 这里临时重建最简材质。"""
    dst = bpy.data.materials.new("FBX_%03d_%s" % (idx, src.name if src else "empty"))
    dst.use_nodes = True
    nt = dst.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    try:
        bsdf.inputs["Roughness"].default_value = 0.7
    except Exception:
        pass
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    img = find_base_image(src)
    if img:
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = img
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        try:
            nt.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
        except Exception:
            pass
    if src:
        dst.diffuse_color = src.diffuse_color
    return dst


@contextlib.contextmanager
def fbx_context(arm, mesh, mute_sk_drivers=False):
    """导出期临时修复: 取消隐藏 / 换 FBX 友好材质 / 只选主骨架+主网格 /
    临时静音 mmd_tools 的 shape key drivers。
    mmd_tools 给每个表情挂了 driver(morph slider), 它会覆盖 Action 的
    key_blocks[].value, 导致 FBX 逐帧采样到恒定 0、表情动画丢失。
    finally 全部还原, 不污染 .blend(本来也不会保存)。"""
    objs = [o for o in (arm, mesh) if o]
    hidden = {o.name: (o.hide_get(), o.hide_render) for o in objs}
    old_mats, new_mats = [], []
    sk = mesh.data.shape_keys if mesh else None
    saved_drivers = []
    try:
        for o in objs:
            o.hide_set(False)
            o.hide_render = False
        if mesh:
            old_mats = list(mesh.data.materials)
            new_mats = [make_fbx_material(m, i) for i, m in enumerate(old_mats)]
            for i, m in enumerate(new_mats):
                mesh.data.materials[i] = m
        if mute_sk_drivers and sk and sk.animation_data:
            for fc in sk.animation_data.drivers:
                saved_drivers.append((fc, fc.mute))
                fc.mute = True
            log("muted %d shape key drivers (morph sliders) so the Action drives the values"
                % len(saved_drivers))
            bpy.context.view_layer.update()
        select_only(objs, arm)
        yield
    finally:
        for fc, was_muted in saved_drivers:
            fc.mute = was_muted
        if saved_drivers:
            bpy.context.view_layer.update()
        if mesh:
            for i, m in enumerate(old_mats):
                mesh.data.materials[i] = m
            for m in new_mats:
                try:
                    bpy.data.materials.remove(m, do_unlink=True)
                except Exception:
                    pass
        for o in objs:
            h, hr = hidden.get(o.name, (False, False))
            o.hide_set(h)
            o.hide_render = hr


def fbx_kwargs(args, path, bake_anim, embed):
    """模型 / 动画 FBX 必须共用这一套参数, 否则 UE 里骨架对不上。"""
    if args.fbx_scale != fbx_contract.EXPECTED_UE_KWARGS["global_scale"]:
        raise ValueError("--fbx-scale 偏离 UE FBX 契约 global_scale=1.0: %r"
                         % args.fbx_scale)
    return fbx_contract.apply(dict(
        filepath=path, check_existing=False,
        use_selection=True,
        object_types={"ARMATURE", "MESH"},
        global_scale=args.fbx_scale,
        apply_unit_scale=True,
        apply_scale_options="FBX_SCALE_NONE",
        use_space_transform=True, bake_space_transform=False,
        axis_forward=CONFIG["FBX_AXIS_FORWARD"],
        axis_up=CONFIG["FBX_AXIS_UP"],
        use_mesh_modifiers=False,      # 不应用 SOLIDIFY 轮廓 / UV_WARP 绑定辅助
        mesh_smooth_type="FACE",
        use_tspace=True,
        add_leaf_bones=False,          # 否则 FBX 多出 543 根 _end 骨
        use_armature_deform_only=False,
        primary_bone_axis="Y", secondary_bone_axis="X",
        bake_anim=bake_anim,
        # 实测(重新导入 FBX 验证): 设 False 会连带丢掉全部 shape key 动画曲线,
        # 表情 FBX 变成空动画。必须 True, 代价是多出静止骨骼曲线(可简化压掉)。
        bake_anim_use_all_bones=True,
        bake_anim_use_nla_strips=False,
        bake_anim_use_all_actions=False,
        bake_anim_force_startend_keying=False,
        bake_anim_step=1.0,
        bake_anim_simplify_factor=args.fbx_simplify,
        path_mode="COPY" if embed else "RELATIVE",
        embed_textures=embed,
        use_custom_props=False,
        use_metadata=False,
    ))


def call_fbx_export(kw):
    # 契约在最终调用点再强制一次：上游构造 kw 被改坏也不会产出偏离契约的 FBX。
    # 不再静默降级 use_tspace=False（那是偏离契约的假成功），失败直接抛错。
    kw = fbx_contract.apply(kw)
    return bpy.ops.export_scene.fbx(**kw)


def set_action(idb, act):
    if idb is None:
        return
    if idb.animation_data is None:
        idb.animation_data_create()
    idb.animation_data.action = act


def log_bbox(mesh, scale):
    if not mesh:
        return
    from mathutils import Vector
    zs = [(mesh.matrix_world @ Vector(c)).z for c in mesh.bound_box]
    log("mesh height %.3f BU (z %.3f..%.3f); FBX global_scale=%s -> UE cm"
        % (max(zs) - min(zs), min(zs), max(zs), scale))


@step("export FBX model")
def export_fbx_model(args, arm, mesh, path):
    log_bbox(mesh, args.fbx_scale)
    if not want_export(path, args):
        return True
    with fbx_context(arm, mesh):
        call_fbx_export(fbx_kwargs(args, path, False, not args.fbx_no_embed))
    check_product(path)
    failed = copy_textures(path, args.force)
    if failed and not args.fbx_no_embed:
        # 该 FBX 声明 embed_textures=True (manifest 的 embed_textures_in_model),
        # 旁路贴图没复制成功 => 产物自包含契约被破坏, UE 导入白模要靠人工发现。
        # 升级为步骤失败 (@step 记 False), 让失败不落盘契约跳过 manifest。
        raise RuntimeError(
            "模型 FBX 声明嵌入贴图但 %d 项贴图复制失败, UE 导入会白模: %s"
            % (len(failed), ["%s -> %s: %s" % f for f in failed[:3]]))


@step("export FBX animation")
def export_fbx_animation(args, arm, mesh, action_name, kind, path,
                         facial_action_name=None):
    """把 VMD 已导入成的骨骼/表情 Action 烘焙成 UE 可导入的 FBX 动画。
    kind=full: 骨骼+表情一起(UE 一次导入得到完整 AnimSequence, 推荐)
    kind=facial: 仅表情曲线(可选叠加层)"""
    if not want_export(path, args):
        return True
    scene = bpy.context.scene
    old = (scene.frame_start, scene.frame_end)
    end = args.fbx_frame_end if args.fbx_frame_end > 0 else (
        args.frame_end if args.frame_end > 0 else old[1])
    sk = mesh.data.shape_keys if mesh else None
    arm_act = arm.animation_data.action if arm.animation_data else None
    sk_act = sk.animation_data.action if sk and sk.animation_data else None
    act = bpy.data.actions.get(action_name)
    if not act:
        raise RuntimeError("Action 不存在: %s" % action_name)
    try:
        scene.frame_start = args.frame_start
        scene.frame_end = end
        if kind == "full":
            set_action(arm, act)
            set_action(sk, bpy.data.actions.get(facial_action_name)
                       if facial_action_name else None)
        elif kind == "bone":
            set_action(arm, act)
            set_action(sk, None)
        else:
            set_action(arm, None)
            set_action(sk, act)
        with fbx_context(arm, mesh, mute_sk_drivers=True):
            call_fbx_export(fbx_kwargs(args, path, True, False))
        log("%s anim: action=%s facial=%s frames %d-%d"
            % (kind, action_name, facial_action_name, args.frame_start, end))
        check_product(path)
    finally:
        set_action(arm, arm_act)
        set_action(sk, sk_act)
        scene.frame_start, scene.frame_end = old


def write_manifest(args, model_dir, entries):
    """每个模型目录写一份导入清单, UE 侧 import_mmd_fbx.py 直接读它。"""
    path = os.path.join(model_dir, CONFIG["MANIFEST_NAME"])
    if args.dry_run:
        log("DRY-RUN would write manifest -> %s" % path)
        return
    scene = bpy.context.scene
    end = args.fbx_frame_end if args.fbx_frame_end > 0 else args.frame_end
    model_name = entries[0]["root"] if entries else os.path.basename(model_dir)
    data = {
        "generator": "Scripts/MV/workflow/s02_model/adapters/mmd/export_mmd_from_blender.py",
        "source_blend": bpy.data.filepath,
        "model_dir": os.path.basename(model_dir),
        "fps": args.fps,
        "frame_start": args.frame_start,
        "frame_end": end,
        "pmx_vmd_scale": args.scale,
        "fbx_simplify": args.fbx_simplify,
        "ue_import": {
            "route": "FBX (native UE import, no MMD plugin needed)",
            # UE 目标目录名不带 -fbx 后缀 (后缀只用于磁盘源目录区分, 导入侧会剥掉)
            "destination_path": "/Game/Characters/NPR/%s" % os.path.basename(model_dir)[:-4]
            if os.path.basename(model_dir).lower().endswith("-fbx")
            else "/Game/Characters/NPR/%s" % os.path.basename(model_dir),
            "reuse_skeleton": "/Game/Characters/Rig/MMD/MMD_Standard_Mesh_Skeleton",
            "retargeted_animations": "/Game/Characters/Motions/Retargeted_GASP",
            "axis_forward": CONFIG["FBX_AXIS_FORWARD"],
            "axis_up": CONFIG["FBX_AXIS_UP"],
            "global_scale": args.fbx_scale,
            "unit": "Blender METRIC -> UE centimeters",
            "add_leaf_bones": False,
            "apply_mesh_modifiers": False,
            "embed_textures_in_model": not args.fbx_no_embed,
            "skeleton": "导入模型 FBX 时优先复用 reuse_skeleton(MMD 骨名一致时可直接播放 1879 支重定向动画); 不兼容才让它新建 Skeleton。动画 FBX 必须对 FbxImportUI.skeleton 指定同一个 Skeleton 并勾选 Import Animations",
            "morph_targets": "导入时勾选 Import Morph Targets; animation_fbx 已含骨骼+表情曲线, facial_anim_fbx 只是可选叠加层",
            "note": "模型与动画 FBX 使用同一套导出参数与骨骼名, 请成套使用, 不要混用其它来源的 FBX",
        },
        "models": entries,
    }
    os.makedirs(model_dir, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    log("manifest -> %s" % path)


# ---------------- 主流程 ----------------
def main():
    args = parse_args()
    log("=" * 60)
    log("MMD headless export start")
    log("blend=%s | outdir=%s | scale=%s | dry_run=%s" % (
        bpy.data.filepath, args.outdir, args.scale, args.dry_run))
    log("mmd_tools available: %s" % hasattr(bpy.ops.mmd_tools, "export_pmx"))
    if not hasattr(bpy.ops.mmd_tools, "export_pmx"):
        raise RuntimeError("mmd_tools 未启用, 无法导出")

    # fps 契约: FBX 导出器按场景 fps 把帧号换算成时间轴, 场景默认 24fps 会让
    # UE 侧以 24fps 解释 30fps 编排的动画 (播放变速)。仅内存覆盖, 不写回 .blend。
    # 注意: RenderSettings.fps 是 int 属性, 赋 float 会 TypeError (静默杀进程)。
    scene = bpy.context.scene
    scene.render.fps = int(args.fps)
    scene.render.fps_base = 1.0
    log("scene fps -> %g (fps 契约, 内存覆盖)" % args.fps)

    # 导出前快照（导出隔离验证）
    pre_snap = export_isolation.snapshot(bpy.context.scene, active_name="")

    missing_tex = -1
    if CONFIG["FIX_TEXTURES"] and not args.no_fix_textures:
        tex_roots = list(CONFIG["TEXTURE_SEARCH_ROOTS"]) + list(args.texture_dir)
        missing_tex = fix_texture_paths(tex_roots)
    else:
        log("texture fix disabled")
    if missing_tex > 0:
        log("WARN: 有 %d 张贴图未修复, 导出后请检查 PMX 贴图" % missing_tex)

    roots = find_roots(args.model_root)
    log("found %d MMD model root(s): %s" % (len(roots), [r.name for r in roots]))
    multi = len(roots) > 1
    entries = []

    for root in roots:
        arm, mesh = find_parts(root)
        log("-" * 60)
        log("model %s | armature=%s | mesh=%s" % (
            root.name, arm.name, mesh.name if mesh else None))
        # 一个模型一个文件夹: <outdir>/<模型名>-fbx/ 放该模型全部 FBX/贴图/清单
        # (与 pmx/<模型名>/ 源目录同层并列, 便于核对)
        model_dir = os.path.join(args.outdir, root.name + "-fbx")
        if not args.dry_run:
            os.makedirs(model_dir, exist_ok=True)
        log("model dir -> %s" % model_dir)
        seg_start = len(RESULTS)   # 本模型的步骤段起点, 供 manifest 失败不落盘判定
        prefix = (root.name + "_") if multi else ""
        sk = mesh.data.shape_keys if mesh else None

        if not args.skip_pmx:
            # PMX 导回原模型文件夹 <名>-blender.pmx (与 -fbx/ 分离: UE 链路只吃 FBX)
            # dry-run 只在 want_export() 里打 would-export 行 (直接 return False),
            # 不建目录(否则「只读」预演会留空目录), 也不会真的调 export_pmx
            pmx_src_dir = os.path.join(args.outdir, root.name)
            pmx = os.path.join(pmx_src_dir, root.name + "-blender.pmx")
            if not args.dry_run:
                os.makedirs(pmx_src_dir, exist_ok=True)
            export_pmx(args, root, pmx)

        # Action 名只解析一次, VMD 与 FBX 动画共用, 保证两者对应同一支舞
        bone_spec = resolve_action(args.bone_action, arm, "bone")
        facial_spec = resolve_action(args.facial_action, sk, "facial") if sk else None

        if not args.skip_vmd:
            # 骨骼 VMD: active = armature
            if bone_spec:
                name = "%s%s.vmd" % (prefix, bone_spec)
                export_vmd(args, arm, os.path.join(model_dir, name), "bone VMD")
            # 表情 VMD: active = 带 shape_keys 的 mesh
            # 不能用 ROOT 一次导(mmd_tools 会取无表情 Action 的 .placeholder)
            if facial_spec:
                name = "%s%s.vmd" % (prefix, facial_spec)
                export_vmd(args, mesh, os.path.join(model_dir, name), "facial VMD")
            elif sk is None:
                log("WARN: 无带 shape_keys 的 mesh, 跳过表情 VMD")

        files = {}
        if not args.skip_fbx:
            model_fbx = os.path.join(model_dir, "%s.fbx" % root.name)
            files["model_fbx"] = os.path.basename(model_fbx)
            export_fbx_model(args, arm, mesh, model_fbx)

            if bone_spec:
                # 主动画: 骨骼 + 表情一次烘焙, UE 导入一次即可
                name = "%s%s_anim.fbx" % (prefix, bone_spec)
                files["animation_fbx"] = name
                export_fbx_animation(args, arm, mesh, bone_spec, "full",
                                     os.path.join(model_dir, name), facial_spec)
            if facial_spec and mesh:
                # 可选叠加层: 只有表情曲线
                name = "%s%s_anim.fbx" % (prefix, facial_spec)
                files["facial_anim_fbx"] = name
                export_fbx_animation(args, arm, mesh, facial_spec, "facial",
                                     os.path.join(model_dir, name))

        entry = {
            "root": root.name,
            "armature": arm.name,
            "mesh": mesh.name if mesh else None,
            "bone_count": len(arm.data.bones),
            "morph_count": len(sk.key_blocks) - 1 if sk else 0,
            "material_count": len(mesh.data.materials) if mesh else 0,
            "bone_action": bone_spec,
            "facial_action": facial_spec,
            "files": files,
        }
        entries.append(entry)
        if not args.skip_fbx:
            # 失败不落盘: 本模型步骤段内任一 FBX 相关步骤 (@step 记 False) 失败,
            # 就不写 ue_import_manifest.json —— 清单引用缺失的 FBX 会让下游
            # import_mmd_fbx.py 按清单导入必失败, 不如显式跳过并计入 bad。
            # (注意: 若目录里残留上一轮成功运行的旧 manifest, 本轮不会删除也不会
            #  覆盖, 下游读到的仍是旧清单 —— 工程约定禁止删文件, 需人工核对。)
            fbx_bad = [n for n, ok, _ in RESULTS[seg_start:]
                       if not ok and n.startswith("export FBX")]
            if fbx_bad:
                log("ERR: 模型 %s 的 FBX 步骤失败 %s, 按失败不落盘契约跳过 %s"
                    % (root.name, fbx_bad, CONFIG["MANIFEST_NAME"]))
            else:
                write_manifest(args, model_dir, [entry])

                # 权威交接包：私有清单仅作调试副产物，UE 生产只读 handoff v1。
                private_path = os.path.join(model_dir, CONFIG["MANIFEST_NAME"])
                with open(private_path, encoding="utf-8") as f:
                    private = json.load(f)
                ue_import = private["ue_import"]
                handoff_dest = ue_import["destination_path"]
                skeleton_asset = ue_import["reuse_skeleton"]
                skeleton_name = skeleton_asset.rsplit("/", 1)[-1]

                handoff_anims = {}
                if "animation_fbx" in entry["files"]:
                    handoff_anims["dance"] = os.path.join(
                        model_dir, entry["files"]["animation_fbx"])
                morph_import = bool(entry.get("morph_count")) \
                    and "facial_anim_fbx" in entry["files"]
                if "facial_anim_fbx" in entry["files"]:
                    anim_id = "expression_morphs" if morph_import else "expression"
                    handoff_anims[anim_id] = os.path.join(
                        model_dir, entry["files"]["facial_anim_fbx"])

                handoff_textures = []
                for dirpath, _, filenames in os.walk(model_dir):
                    for fn in filenames:
                        if fn.lower().endswith(TEX_EXT):
                            handoff_textures.append(os.path.join(dirpath, fn))

                handoff_path = os.path.join(model_dir, "handoff_manifest.json")
                source_files = [bpy.data.filepath] + [
                    os.path.join(model_dir, name)
                    for name in entry["files"].values()]
                write_handoff(
                    handoff_path,
                    "%s/%s" % (handoff_dest, entry["root"]),
                    os.path.join(model_dir, entry["files"]["model_fbx"]),
                    skeleton_asset=skeleton_asset,
                    skeleton_name=skeleton_name,
                    anim_fbx_by_id=handoff_anims,
                    textures=tuple(sorted(handoff_textures)),
                    morph_import=morph_import,
                    exporter="export_mmd_from_blender.py",
                    source_files=source_files,
                )
                log("authoritative handoff -> %s" % handoff_path)

    log("-" * 60)
    for name, ok, info in RESULTS:
        log("[%s] %s (%s)" % ("OK " if ok else "ERR", name, info))
    bad = [n for n, ok, _ in RESULTS if not ok]
    log("EXPORT %s (%d/%d steps ok)" % (
        "DONE" if not bad else "PARTIAL: %s" % bad,
        len(RESULTS) - len(bad), len(RESULTS)))

    # 导出隔离验证：场景未被改动。选择集是 FBX 导出器的文档化副作用
    # （会选中被导出对象）, 无头一次性流程里放行; 其余维度仍严格。
    if not args.dry_run:
        try:
            export_isolation.assert_unchanged(pre_snap, bpy.context.scene,
                                              active_name="",
                                              ignore=("selection",))
        except RuntimeError as e:
            log("WARN: 导出隔离检查失败: %s" % e)
            bad.append("export_isolation_assert")

        # 产物完整性验证
        for entry in entries:
            for fname in entry["files"].values():
                fpath = os.path.join(model_dir, fname)
                if os.path.isfile(fpath):
                    try:
                        export_isolation.verify_artifact(fpath)
                    except RuntimeError as e:
                        log("WARN: 产物验证失败 %s: %s" % (fname, e))
                        bad.append("verify_artifact:%s" % fname)

    if not args.dry_run:
        try:
            out = report_path(CONFIG["LOG_NAME"])
            with open(out, "w", encoding="utf-8") as f:
                f.write("\n".join(DETAIL))
            log("report -> %s" % out)
            # 统一报告契约：envelope JSON 与旧 .txt 并存；.txt 供人读，
            # .json 供验收消费（指纹 / epoch / run_complete / verdict）。
            jout = out[:-4] + ".json"
            ok_steps = sum(1 for _, ok, _ in RESULTS if ok)
            mv_report.write_report(
                jout,
                {
                    "blend": bpy.data.filepath,
                    "models": entries,
                    "steps": [{"name": n, "ok": ok, "info": info}
                              for n, ok, info in RESULTS],
                    "failed": bad,
                },
                generator="export_mmd_from_blender.py",
                verdict=(mv_report.VERDICT_FAIL if bad
                         else mv_report.VERDICT_PASS),
                counts={"PASS": ok_steps, "FAIL": len(bad)},
                run_complete=not bad,
                sources=[bpy.data.filepath] if bpy.data.filepath else [])
            log("envelope -> %s" % jout)
        except Exception as e:
            log("WARN: 报告写入失败: %s" % e)
    log("=" * 60)
    if bad:
        sys.exit(1)


main()

# -*- coding: utf-8 -*-
"""
UE 原生 FBX 路线: 导入 Blender 导出的模型/动画 FBX, 绑定已有重定向动画并验证。

源:   Assets/mmd/pmx-vmd/<模型>-fbx/   (export_mmd_from_blender.py 按模型分目录产出)
清单: <模型-fbx目录>/ue_import_manifest.json
目标: 模型 → /Game/Characters/NPR/<模型名>/
      VMD 导出的动画 FBX → /Game/Characters/NPR/VMD/

运行 (先关闭 GUI 编辑器):
  UnrealEditor-Cmd.exe VirtualStudio.uproject -run=pythonscript \
    -script="Scripts/MV/workflow/s02_model/adapters/mmd/import_mmd_fbx.py" -nullrhi -unattended -nopause

环境变量:
  MMD_FBX_MODEL       模型目录名 (默认自动探测 Assets/mmd/pmx*/ 下第一个含
                      ue_import_manifest.json 的 <模型>-fbx 目录)
  MMD_FBX_SKELETON    new   = 让 UE 新建 Skeleton (默认, 推荐)
                      reuse = 复用 MMD_Standard_Mesh_Skeleton (511 vs 543 骨会报合并失败)
  MMD_FBX_SKIP_ANIM   1 = 只导模型, 不导动画
  MMD_FBX_CLEAN       1 = 导入前清空目标目录 (首次导入 / 从 reuse 切回 new 时用)
  MMD_FBX_FACIAL      1 = 连纯表情叠加 FBX 一起导 (当前 UE 会报无内容, 默认跳过)

已知限制: FBX 里确有 47 个 shape keys (Blender 重导入验证), 但 UE 5.8 的
Interchange 与 legacy 导入器都产出 0 个 Morph Target; 骨骼舞蹈动画不受影响。
不要在 commandlet 里改 InterchangeGenericMeshPipeline 的 CDO 阈值, 会触发
AnimSequenceHelpers.cpp 的 SourceSkeleton 断言崩溃 (EXIT=3)。
报告: Saved/MV/Log/<YYYYMMDD>/MMDFBXImport_result.txt
"""
import json
import os
import sys

import unreal

# 目录重组: 自举上级目录进 sys.path (mv_log/mv_common 仍在 MV 根)
# 自举: mmd→adapters→s02_model→workflow→Scripts/MV (5 层 dirname)
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))))))


from mv_log import report_path

_HERE = os.path.dirname(os.path.abspath(__file__))
# 脚本在 stages/s02_model/ 子目录, 上溯四级: s02_model/ -> stages/ -> MV/ -> 工程根
_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(_HERE))))))
EXPORT_ROOT = os.path.join(_ROOT, "Assets", "mmd", "pmx-vmd")
# 回退: 旧版导出目录布局 (LanRuo-fbx 等直接放 pmx 下)
EXPORT_ROOT_FALLBACK = os.path.join(_ROOT, "Assets", "mmd", "pmx")
# 新工作流目录约定 (AGENTS.md):
#   模型资产 → /Game/Characters/NPR/<模型名>/
#   VMD 导出的动画 FBX → /Game/Characters/NPR/VMD/
MODEL_DEST_ROOT = "/Game/Characters/NPR"
ANIM_DEST = MODEL_DEST_ROOT + "/VMD"


def _detect_model():
    """默认模型: 优先环境变量, 否则自动挑一个真实存在的 <模型>-fbx 源目录。

    旧默认值 "lanruo_Apose" 是 UE 资产名, 磁盘上并没有同名目录,
    不带环境变量直接跑会落到空目录并报 manifest 不存在。
    """
    env = os.environ.get("MMD_FBX_MODEL")
    if env:
        return env
    for root in (EXPORT_ROOT, EXPORT_ROOT_FALLBACK):
        if not os.path.isdir(root):
            continue
        for d in sorted(os.listdir(root)):
            if os.path.isfile(os.path.join(root, d, "ue_import_manifest.json")):
                return d
    for root in (EXPORT_ROOT, EXPORT_ROOT_FALLBACK):
        if os.path.isdir(root):
            dirs = sorted(d for d in os.listdir(root)
                          if os.path.isdir(os.path.join(root, d)))
            if dirs:
                return dirs[0]
    return "LanRuo-fbx"


MODEL = _detect_model()
# UE 资产名统一剥 -fbx 后缀 (磁盘源目录带后缀, UE 内容目录不带)
MODEL_BASE = MODEL[:-4] if MODEL.lower().endswith("-fbx") else MODEL
# 实测复用 MMD_Standard_Mesh_Skeleton 会触发 Interchange
# "无法将骨骼树与现有骨架合并" (FBX 543 骨 vs 标准骨架 511 骨), 退出码 1 且 bind pose 报错。
# 默认让 UE 新建 Skeleton, 再用 IK Retargeter 把已有动画绑过来。
SKELETON_MODE = os.environ.get("MMD_FBX_SKELETON", "new")
SKIP_ANIM = os.environ.get("MMD_FBX_SKIP_ANIM") == "1"
REPORT_NAME = "MMDFBXImport_result.txt"

LINES = []


def log(msg):
    LINES.append(str(msg))
    unreal.log("[MMDFBX] %s" % msg)


def enum_value(cls, keyword):
    name = next((n for n in dir(cls) if keyword.upper() in n.upper()), None)
    return getattr(cls, name) if name else None


def asset_path(dest, name):
    return "%s/%s.%s" % (dest, name, name)


def path_of(obj):
    try:
        return obj.get_path_name() if obj else "<None>"
    except Exception:
        return repr(obj)


def try_prop(obj, names):
    """UE 5.8 部分属性名与旧版不同, 逐个试, 返回 (名字, 值)。"""
    for n in names:
        try:
            v = obj.get_editor_property(n)
            if v is not None:
                return n, v
        except Exception:
            continue
    return None, None


def set_if(obj, name, value):
    try:
        obj.set_editor_property(name, value)
        return True
    except Exception as e:
        log("WARN: 设置 %s 失败: %r" % (name, e))
        return False


def make_task(filename, dest, name, options):
    t = unreal.AssetImportTask()
    t.filename = filename
    t.destination_path = dest
    t.destination_name = name
    t.automated = True
    t.replace_existing = True
    t.save = True
    t.options = options
    return t


def import_mesh_options(skeleton):
    o = unreal.FbxImportUI()
    set_if(o, "import_mesh", True)
    set_if(o, "import_as_skeletal", True)
    set_if(o, "import_animations", False)
    set_if(o, "import_materials", True)
    set_if(o, "import_textures", True)
    set_if(o, "automated_import_should_detect_type", False)
    mt = enum_value(unreal.FBXImportType, "SKELETAL")
    if mt is not None:
        set_if(o, "mesh_type_to_import", mt)
    if skeleton is not None:
        set_if(o, "skeleton", skeleton)
    # 5.8 实测 FbxSkeletalMeshImportData 没有 import_morph_targets;
    # Morph Target 由 FBX 内 BlendShape 自动导入, 属性存在时才显式打开。
    try:
        smid = o.get_editor_property("skeletal_mesh_import_data")
        if smid and "import_morph_targets" in dir(smid):
            set_if(smid, "import_morph_targets", True)
    except Exception:
        pass
    return o


def import_anim_options(skeleton):
    o = unreal.FbxImportUI()
    set_if(o, "import_mesh", False)
    set_if(o, "import_animations", True)
    set_if(o, "import_materials", False)
    set_if(o, "import_textures", False)
    set_if(o, "automated_import_should_detect_type", False)
    mt = enum_value(unreal.FBXImportType, "ANIM")
    if mt is not None:
        set_if(o, "mesh_type_to_import", mt)
    if skeleton is not None:
        set_if(o, "skeleton", skeleton)
    return o


def run_task(task, label):
    log("import %s: %s -> %s/%s" % (
        label, task.filename, task.destination_path, task.destination_name))
    try:
        unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
        unreal.SystemLibrary.collect_garbage()
    except Exception as e:
        log("ERR import %s: %r" % (label, e))
        return False
    p = asset_path(task.destination_path, task.destination_name)
    obj = unreal.load_asset(p)
    log("import %s: asset=%s" % (label, "OK" if obj else "MISSING"))
    return obj is not None


def describe_mesh(mesh, dest, expected):
    skel = None
    try:
        skel = mesh.get_editor_property("skeleton")
    except Exception as e:
        log("WARN: 读取 skeleton 失败: %r" % e)
    log("[mesh] class=%s skeleton=%s" % (mesh.get_class().get_name(), path_of(skel)))

    _, mats = try_prop(mesh, ["materials", "static_materials"])
    log("[mesh] material_slots=%s (manifest=%s)" % (
        len(mats) if mats is not None else "n/a", expected.get("material_count")))

    # 骨骼数: Skeleton.bone_tree 是最稳的入口
    if skel:
        _, tree = try_prop(skel, ["bone_tree"])
        log("[mesh] bones=%s (manifest=%s)" % (
            len(tree) if tree is not None else "n/a", expected.get("bone_count")))

    # 5.8 的 SkeletalMesh 没有 get_morph_target_names(), 改用属性探测
    _, morphs = try_prop(mesh, ["morph_targets", "morph_target_names"])
    log("[mesh] morph_targets=%s (manifest=%s)" % (
        len(morphs) if morphs is not None and hasattr(morphs, "__len__") else "n/a",
        expected.get("morph_count")))

    try:
        assets = unreal.EditorAssetLibrary.list_assets(dest, recursive=False, include_folder=False)
        counts = {}
        for a in assets:
            try:
                ad = unreal.EditorAssetLibrary.find_asset_data(a)
                cls = str(ad.asset_class_path.asset_name)
                counts[cls] = counts.get(cls, 0) + 1
            except Exception:
                pass
        log("[mesh] sibling assets=%d classes=%s" % (len(assets), counts))
    except Exception as e:
        log("[mesh] sibling assets=n/a (%r)" % e)
    return skel


def describe_anim(anim, label):
    skel = None
    try:
        skel = anim.get_editor_property("skeleton")
    except Exception:
        pass
    _, length = try_prop(anim, ["sequence_length"])
    _, rate = try_prop(anim, ["frame_rate"])
    log("[%s] class=%s skeleton=%s length=%s fps=%s" % (
        label, anim.get_class().get_name(), path_of(skel), length, rate))
    return skel


def fallback_manifest(model_dir):
    """清单还没写出(或只拷了 FBX)时, 按目录里的文件名回退构造。"""
    if not os.path.isdir(model_dir):
        return None
    fbxs = sorted(f for f in os.listdir(model_dir) if f.lower().endswith(".fbx"))
    if not fbxs:
        return None
    # 文件名匹配: 先试剥后缀的模型名, 再试原名, 最后取字典序第一个
    model_fbx = next((f for f in fbxs if f.lower() in
                      ("%s.fbx" % MODEL_BASE.lower(), "%s.fbx" % MODEL.lower())), fbxs[0])
    anims = [f for f in fbxs if f.endswith("_anim.fbx") and f != model_fbx]
    files = {"model_fbx": model_fbx}
    bone = next((f for f in anims if "facial" not in f), None)
    facial = next((f for f in anims if "facial" in f), None)
    if bone:
        files["animation_fbx"] = bone
    if facial:
        files["facial_anim_fbx"] = facial
    return {
        "model_dir": MODEL_BASE,
        "fps": 30.0, "frame_start": 1, "frame_end": 0,
        "models": [{
            "root": MODEL_BASE, "bone_count": 0, "morph_count": 0, "material_count": 0,
            "bone_action": None, "facial_action": None, "files": files,
        }],
        "ue_import": {
            "destination_path": "%s/%s" % (MODEL_DEST_ROOT, MODEL_BASE),
            "reuse_skeleton": "/Game/Characters/Rig/MMD/MMD_Standard_Mesh_Skeleton",
            "retargeted_animations": "/Game/Characters/Motions/Retargeted_GASP",
        },
    }


def configure_interchange():
    """只读诊断: 实测在 commandlet 里改 Interchange CDO 会触发
    AnimSequenceHelpers.cpp 的 SourceSkeleton 断言崩溃(EXIT=3), 所以这里不改。"""
    try:
        cdo = unreal.get_default_object(unreal.InterchangeGenericMeshPipeline)
        log("interchange CDO: import_morph_targets=%s threshold=%s" % (
            cdo.get_editor_property("import_morph_targets"),
            cdo.get_editor_property("morph_threshold_position")))
    except Exception as e:
        log("WARN: 读取 Interchange CDO 失败: %r" % e)


def main():
    ok = True
    log("=" * 60)
    log("MMD FBX import start | model=%s | skeleton_mode=%s" % (MODEL, SKELETON_MODE))
    configure_interchange()
    model_dir = os.path.join(EXPORT_ROOT, MODEL)
    manifest_path = os.path.join(model_dir, "ue_import_manifest.json")
    if not os.path.isfile(manifest_path):
        model_dir = os.path.join(EXPORT_ROOT_FALLBACK, MODEL)
        manifest_path = os.path.join(model_dir, "ue_import_manifest.json")
    # 回退 manifest 的 fps=30.0 是硬编码、无法自证,
    # 仅当 FBX 本身就是 30fps 导出时才成立。
    if not os.path.isfile(manifest_path):
        log("WARN: manifest 尚未生成, 按目录内容回退探测: %s" % manifest_path)
        manifest = fallback_manifest(model_dir)
        if manifest is None:
            log("ERR: 目录里没有 FBX, 无法导入: %s" % model_dir)
            return False
    else:
        with open(manifest_path, "r", encoding="utf-8") as f:
            manifest = json.load(f)
    try:
        entry = manifest["models"][0]
        ue = manifest.get("ue_import", {})
        # 新目录约定: 模型 → /Game/Characters/NPR/<模型名>/ (manifest 里的旧 destination_path 仅作参考)
        # UE 目录名不带 -fbx 后缀 (导入后都是 FBX 来源, 后缀只用于磁盘源目录区分)
        model_name = MODEL[:-4] if MODEL.lower().endswith("-fbx") else MODEL
        dest = "%s/%s" % (MODEL_DEST_ROOT, model_name)
        files = entry["files"]
        fps = manifest["fps"]
        if abs(fps - 30) > 1e-6:
            # fps 不一致只记失败, 不中断导入 (产物仍可能有用, 由编排层判定)
            log("ERR: manifest fps=%s ≠ 30（工程编排为 30fps，需 Blender 侧重导）" % fps)
            ok = False
        log("manifest: frame %s-%s @%s fps | bones=%s morphs=%s materials=%s" % (
            manifest["frame_start"], manifest["frame_end"], fps,
            entry["bone_count"], entry["morph_count"], entry["material_count"]))
    except (KeyError, IndexError, TypeError) as e:
        log("ERR: manifest 字段缺失: %r" % e)
        return False
    log("destination: %s" % dest)
    # 默认不删; 仅首次导入或从 reuse 切回 new 时需要 MMD_FBX_CLEAN=1
    if (SKELETON_MODE == "new" and os.environ.get("MMD_FBX_CLEAN", "0") == "1"
            and unreal.EditorAssetLibrary.does_directory_exist(dest)):
        # replace_existing 会沿用旧 mesh 的 Skeleton, 导致继续挂在 511 骨标准骨架上,
        # 动画 FBX 的 _shadow_* 等轨道就找不到骨骼索引。清目录才能强制新建 543 骨 Skeleton。
        log("清空目标目录以强制新建 Skeleton (MMD_FBX_CLEAN=0 可关闭): %s" % dest)
        log("delete_directory = %s" % unreal.EditorAssetLibrary.delete_directory(dest))
        unreal.SystemLibrary.collect_garbage()
    unreal.EditorAssetLibrary.make_directory(dest)

    reuse_skel_path = ue.get("reuse_skeleton", "")
    reuse_skel = unreal.load_asset(reuse_skel_path) if reuse_skel_path else None
    log("reuse skeleton: %s -> %s" % (reuse_skel_path, "OK" if reuse_skel else "MISSING"))

    # ---- 1. 模型 FBX ----
    model_fbx = os.path.join(model_dir, files["model_fbx"])
    if not os.path.isfile(model_fbx):
        log("ERR: 模型 FBX 不存在: %s" % model_fbx)
        return False
    mesh_name = os.path.splitext(files["model_fbx"])[0]  # 资产名沿用 FBX 文件名 (与既有引用一致)
    want_reuse = SKELETON_MODE == "reuse" and reuse_skel is not None
    ok = run_task(make_task(model_fbx, dest, mesh_name,
                            import_mesh_options(reuse_skel if want_reuse else None)),
                  "model")
    if not ok and want_reuse:
        log("复用骨架导入失败, 回退为新建 Skeleton 重导一次")
        want_reuse = False
        ok = run_task(make_task(model_fbx, dest, mesh_name, import_mesh_options(None)),
                      "model(new skeleton)")
    if not ok:
        log("ERR: 模型导入失败, 终止")
        return False

    mesh = unreal.load_asset(asset_path(dest, mesh_name))
    mesh_skel = describe_mesh(mesh, dest, entry)
    if want_reuse and reuse_skel is not None and path_of(mesh_skel) != path_of(reuse_skel):
        log("WARN: 指定了复用骨架但实际得到 %s (UE 判定骨骼不兼容)" % path_of(mesh_skel))

    # ---- 2. 动画 FBX (必须指定模型实际使用的 Skeleton) ----
    anim_skels = {}
    if not SKIP_ANIM and mesh_skel is not None:
        # facial_anim_fbx 只有表情曲线; 在 Morph Target 未导入时会报
        # "源数据中没有要导入的内容", 让 commandlet 退出码变 1, 默认跳过。
        keys = [("animation_fbx", "dance")]
        if os.environ.get("MMD_FBX_FACIAL", "0") == "1":
            keys.append(("facial_anim_fbx", "facial"))
        for key, label in keys:
            fname = files.get(key)
            if not fname:
                continue
            fbx = os.path.join(model_dir, fname)
            if not os.path.isfile(fbx):
                # 回退: 动画 FBX 在源根目录 (pmx-vmd)、模型目录同级 (pmx) 或动作目录 (vmd)
                vmd_root = os.path.join(_ROOT, "Assets", "mmd", "vmd")
                for alt in (EXPORT_ROOT, EXPORT_ROOT_FALLBACK, vmd_root):
                    cand = os.path.join(alt, fname)
                    if os.path.isfile(cand):
                        fbx = cand
                        break
            if not os.path.isfile(fbx):
                log("WARN: 动画 FBX 不存在, 跳过: %s" % fname)
                continue
            name = os.path.splitext(fname)[0]
            # VMD 导出的动画 FBX → /Game/Characters/NPR/VMD/ (与模型目录分离)
            anim_dest = ANIM_DEST
            unreal.EditorAssetLibrary.make_directory(anim_dest)
            if run_task(make_task(fbx, anim_dest, name, import_anim_options(mesh_skel)), label):
                anim = unreal.load_asset(asset_path(anim_dest, name))
                anim_skels[label] = describe_anim(anim, label)
            else:
                log("ERR: 动画导入失败: %s (%s)" % (fname, label))
                ok = False
    elif SKIP_ANIM:
        log("MMD_FBX_SKIP_ANIM=1, 跳过动画导入")

    # ---- 3. 绑定已有的动画重定向 ----
    anim_root = ue.get("retargeted_animations", "/Game/Characters/Motions/Retargeted_GASP")
    sample = anim_root + "/M_Neutral_Walk_Loop_F"
    g = unreal.load_asset(sample)
    if g is None:
        log("ERR: 重定向样本动画不存在: %s" % sample)
        ok = False
    else:
        g_skel = describe_anim(g, "retargeted_sample")
        same = path_of(g_skel) == path_of(mesh_skel)
        log("[bind] mesh=%s" % path_of(mesh_skel))
        log("[bind] retargeted=%s" % path_of(g_skel))
        log("[bind] SAME=%s -> %s" % (
            same,
            "1879 支重定向动画可直接挂到该模型的动画轨 (零重定向)"
            if same else
            "骨架不同: 需建目标 IKRig + IKRetargeter(源 IKR_MMD_Standard) 把动画重定向到该模型, 或在 ABP_Post 配 Retarget Pose From Mesh"))
        for label, skel in anim_skels.items():
            log("[bind] %s anim skeleton match mesh: %s" % (
                label, path_of(skel) == path_of(mesh_skel)))

    log("[next] 接入 MV 管线时把 CONFIG_MMD.CHAR_MESH 设为 %s" % asset_path(dest, mesh_name))
    log("=" * 60)
    return ok


_ok = False
try:
    _ok = main()
except Exception as e:
    import traceback
    log("FATAL: %r" % e)
    log(traceback.format_exc())
finally:
    out = report_path(REPORT_NAME)
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(LINES))
    unreal.log("[MMDFBX] report -> %s" % out)
raise SystemExit(0 if _ok else 1)

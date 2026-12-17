# -*- coding: utf-8 -*-
"""GASP 动画 (SKM_Manny 骨架) -> MMD_Standard 骨架 批量重定向。

无头运行:
  UnrealEditor-Cmd.exe VirtualStudio.uproject -run=pythonscript
    -script="<工程>/Scripts/MV/workflow/s04_anim/retarget/retarget_gasp_to_standard.py" -unattended -nopause -nullrhi

流程:
  1. 确认 Manny 侧 IKRig (IK_Mannequin, 无链则补建)
  2. 创建 MMD_Standard 侧 IKRig + 重定向链 (MMD 日文骨骼名)
  3. 创建 RTG Manny->MMD_Standard, 补默认 op 栈 + 显式链映射
  4. GASP 动画批量重定向到 /Game/Characters/Motions/Retargeted_GASP/

环境变量:
  GASP_FULL=1         全量(默认抽样)
  GASP_REGENERATE=1   已存在的产物也重跑(必须! 早期 RTG 无 op 栈时产物全是静止姿态)
  GASP_CHUNK=N        每个子批的动画数(默认 20)
结果写入 Saved/MV/Log/<YYYYMMDD>/_retarget_gasp_out.txt

重要: IKRetargeter 只有 source/target IKRig 而没有 retarget op 栈时,
run_batch_retarget 会"成功"产出骨架正确但骨骼全静止的 AnimSequence。
必须 add_default_ops() 并逐链 set_source_chain 校验, 否则动画复用是假的。
"""
# 目录重组: 自举上级目录进 sys.path (mv_log/mv_common 仍在 MV 根)
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))))

import io
import os

import unreal

OUT_LINES = []


def p(msg):
    OUT_LINES.append(str(msg))
    try:
        unreal.log(msg)
    except Exception:
        pass


def flush():
    """报告逐批落盘: 中途硬崩(OOM)也保留已完成部分"""
    try:
        with io.open(OUT_FILE, "w", encoding="utf-8") as f:
            f.write("\n".join(OUT_LINES))
    except Exception:
        pass


MANNY_MESH = "/Game/Characters/Mannequins/Meshes/SKM_Manny"
MANNY_IKRIG = "/Game/Characters/Mannequins/Rigs/IK_Mannequin"
STD_MESH = "/Game/Characters/Rig/MMD/MMD_Standard_Mesh"
STD_IKRIG = "/Game/Characters/Rig/MMD/IKR_MMD_Standard"
RTG_PATH = "/Game/Characters/Rig/MMD/RTG_Manny_To_MMD_Standard"
GASP_ROOT = "/Game/Animations/GASP/Animations"
TARGET_ROOT = "/Game/Characters/Motions/Retargeted_GASP"
DUP_COUNT = 0  # 重名动画计数 (build_batches 内更新, 计入最终汇总 fail)
from mv_log import report_path
OUT_FILE = report_path("_retarget_gasp_out.txt")
REGENERATE = os.environ.get("GASP_REGENERATE") == "1"
CHUNK_SIZE = int(os.environ.get("GASP_CHUNK", "20"))

# 抽样: 每分类取的动画数量上限 (0=跳过该分类)
SAMPLE_PLAN = {
    "Idle": 2,
    "Walk": 3,
    "Run": 3,
    "Sprint": 2,
    "Jump": 3,
    "Crouch": 2,
    "Slide": 1,
    "Traversal": 2,
}

# MMD 骨骼候选名 (按优先级)
BONE_CANDIDATES = {
    "root": ["センター", "center", "Center"],
    "spine": ["上半身", "上半身2"],
    "neck": ["首"],
    "head": ["頭"],
    "clavicle_l": ["左肩"],
    "upperarm_l": ["左腕"],
    "lowerarm_l": ["左ひじ"],
    "hand_l": ["左手首"],
    "clavicle_r": ["右肩"],
    "upperarm_r": ["右腕"],
    "lowerarm_r": ["右ひじ"],
    "hand_r": ["右手首"],
    "thigh_l": ["左足"],
    "calf_l": ["左ひざ"],
    "foot_l": ["左足首"],
    "ball_l": ["左つま先"],
    "thigh_r": ["右足"],
    "calf_r": ["右ひざ"],
    "foot_r": ["右足首"],
    "ball_r": ["右つま先"],
}

# 目标重定向链: (链名, start, end)
STD_CHAINS = [
    ("Spine", "spine"),
    ("Head", "neck"),        # start=首 end=頭 (end 单独解析)
    ("LeftArm", "clavicle_l"),
    ("RightArm", "clavicle_r"),
    ("LeftLeg", "thigh_l"),
    ("RightLeg", "thigh_r"),
]
# end 骨 (链末端)
CHAIN_END = {
    "Spine": "neck",
    "Head": "head",
    "LeftArm": "hand_l",
    "RightArm": "hand_r",
    "LeftLeg": "foot_l",
    "RightLeg": "foot_r",
}

MANNY_CHAINS = [
    ("Spine", "spine_01", "spine_03"),
    ("Head", "neck_01", "head"),
    ("LeftArm", "clavicle_l", "hand_l"),
    ("RightArm", "clavicle_r", "hand_r"),
    ("LeftLeg", "thigh_l", "foot_l"),
    ("RightLeg", "thigh_r", "foot_r"),
]


def load(path, label):
    a = unreal.load_asset(path)
    if a is None:
        p("[err] NOT FOUND: %s (%s)" % (path, label))
    return a


def create_asset(path, cls, factory=None):
    """UE5.8: EditorAssetLibrary.create_asset 已移除, 用 AssetTools"""
    name = path.rsplit("/", 1)[-1]
    pkg = path.rsplit("/", 1)[0]
    tools = unreal.AssetToolsHelpers.get_asset_tools()
    # 依次尝试: 默认 None -> 同名 Factory 类 -> 通配 Factory 候选
    candidates = [None]
    cls_name = cls.static_class().get_name()
    for attr in dir(unreal):
        if "Factory" in attr and cls_name.lower() in attr.lower():
            candidates.append(getattr(unreal, attr))
    for f in candidates:
        try:
            inst = f() if isinstance(f, type) else None
            a = tools.create_asset(name, pkg, cls, inst)
            if a:
                return a
        except Exception as e:
            p("[warn] create_asset factory=%s: %s" % (getattr(f, "__name__", f), e))
    p("[err] create_asset 失败: %s" % path)
    return None


def make_bone_exists_fn(ctl):
    """用 IKRigController.get_ref_pose_transform_of_bone 验证骨名是否存在"""
    cache = {}

    def exists(name):
        if name in cache:
            return cache[name]
        try:
            ctl.get_ref_pose_transform_of_bone(name)
            cache[name] = True
        except Exception:
            cache[name] = False
        return cache[name]

    return exists


def resolve_chain_bones(exists):
    """骨名候选 -> 实际存在的骨名; 返回 (链定义, 缺失列表, root)"""
    found = {}

    def find(key):
        if key in found:
            return found[key]
        for cand in BONE_CANDIDATES[key]:
            if exists(cand):
                found[key] = cand
                return cand
        return None

    chains = []
    missing = []
    for chain_name, start_key in STD_CHAINS:
        s = find(start_key)
        e = find(CHAIN_END[chain_name])
        if s and e:
            chains.append((chain_name, s, e))
        else:
            missing.append("%s(start=%s end=%s)" % (chain_name, s, e))
    root = find("root")
    return chains, missing, root


def ensure_manny_ikrig():
    rig = load(MANNY_IKRIG, "Manny IKRig")
    if rig is None:
        return None, []
    try:
        ctl = unreal.IKRigController.get_controller(rig)
        mesh = ctl.get_skeletal_mesh()
        p("[ikrig] %s mesh=%s" % (MANNY_IKRIG, mesh.get_path_name() if mesh else None))
        existing = [(c.get_editor_property("chain_name"),
                     c.get_editor_property("start_bone"),
                     c.get_editor_property("end_bone"))
                    for c in ctl.get_retarget_chains()]
        p("[ikrig] existing chains: %s" % existing)
        if not existing:
            ctl.set_skeletal_mesh(load(MANNY_MESH, "SKM_Manny"))
            for name, s, e in MANNY_CHAINS:
                try:
                    ctl.add_retarget_chain(name, s, e)
                except Exception:
                    try:
                        ctl.set_retarget_chain_start_bone(name, s)
                        ctl.set_retarget_chain_end_bone(name, e)
                    except Exception as e2:
                        p("[err] add manny chain %s: %s" % (name, e2))
            unreal.EditorAssetLibrary.save_asset(MANNY_IKRIG, only_if_is_dirty=True)
            existing = [(c.get_editor_property("chain_name"),
                         c.get_editor_property("start_bone"),
                         c.get_editor_property("end_bone"))
                        for c in ctl.get_retarget_chains()]
            p("[ikrig] chains after build: %s" % existing)
        return rig, existing
    except Exception as e:
        p("[err] manny ikrig fail: %s" % e)
        return rig, []


def build_std_ikrig():
    rig = load(STD_IKRIG, "标准 IKRig")
    if rig is None:
        rig = create_asset(STD_IKRIG, unreal.IKRigDefinition)
        if rig is None:
            p("[err] create IKRig failed: %s" % STD_IKRIG)
            return None, []
    try:
        ctl = unreal.IKRigController.get_controller(rig)
        ctl.set_skeletal_mesh(load(STD_MESH, "MMD_Standard_Mesh"))
        chains, missing, root = resolve_chain_bones(make_bone_exists_fn(ctl))
        p("[std] resolved chains: %s" % chains)
        p("[std] missing: %s root=%s" % (missing, root))
        if missing:
            p("[err] 标准骨架缺链骨, 中止")
            return None, []
        for old in ctl.get_retarget_chains():
            ctl.remove_retarget_chain(old.get_editor_property("chain_name"))
        for name, s, e in chains:
            try:
                ctl.add_retarget_chain(name, s, e)
            except Exception:
                try:
                    ctl.add_retarget_chain(name, s, e, name + "_goal")
                except Exception as e2:
                    p("[err] add std chain %s: %s" % (name, e2))
        try:
            ctl.set_retarget_root(root)
        except Exception as e:
            p("[warn] set_retarget_root(%s): %s" % (root, e))
        unreal.EditorAssetLibrary.save_asset(STD_IKRIG, only_if_is_dirty=True)
        built = [(c.get_editor_property("chain_name"),
                  c.get_editor_property("start_bone"),
                  c.get_editor_property("end_bone"))
                 for c in ctl.get_retarget_chains()]
        p("[std] chains built: %s" % built)
        return rig, built
    except Exception as e:
        p("[err] build std ikrig: %s" % e)
        return None, []


def build_rtg(manny_rig, std_rig):
    rtg = load(RTG_PATH, "RTG")
    if rtg is None:
        rtg = create_asset(RTG_PATH, unreal.IKRetargeter)
        if rtg is None:
            p("[err] create RTG failed")
            return None
    rtg.set_editor_property("source_ik_rig_asset", manny_rig)
    rtg.set_editor_property("target_ik_rig_asset", std_rig)
    try:
        ctl = unreal.IKRetargeterController.get_controller(rtg)
        # 关键: 只设 source/target IKRig 的 RTG 没有 retarget op 栈,
        # run_batch_retarget 会产出"骨架正确但骨骼全静止"的动画。
        if ctl.get_num_retarget_ops() == 0:
            ctl.add_default_ops()
            p("[rtg] add_default_ops -> %d ops" % ctl.get_num_retarget_ops())
        if ctl.get_num_retarget_ops() == 0:
            p("[err] RTG op 栈为空, 中止 (否则又是 1879 支静止动画)")
            return None
        # 逐链显式映射 (auto_map_chains 需要 auto_map_type 且结果不可控)
        bad = []
        for name, _, _ in MANNY_CHAINS:
            try:
                ctl.set_source_chain(name, name)
            except Exception as e:
                p("[err] set_source_chain %s: %s" % (name, e))
            got = ctl.get_source_chain(name)
            if str(got) != name:
                bad.append("%s->%s" % (name, got))
        p("[rtg] chain mappings bad=%s" % bad)
        if bad:
            p("[err] 链映射未生效, 中止")
            return None
    except Exception as e:
        p("[err] rtg controller: %s" % e)
        return None
    unreal.EditorAssetLibrary.save_asset(RTG_PATH, only_if_is_dirty=False)
    return rtg


SKIP_CATEGORIES = {"AimOffset", "LookAtPOI", "ExperimentalStateMachineData", "Poses"}
# 全量模式: 环境变量 GASP_FULL=1 (其余分类全部重定向; 排除加法/技术性分类)


def pick_sample_anims():
    ar = unreal.AssetRegistryHelpers.get_asset_registry()
    picked = []
    for cat, limit in SAMPLE_PLAN.items():
        if limit <= 0:
            continue
        files = unreal.EditorAssetLibrary.list_assets("%s/%s" % (GASP_ROOT, cat), False, False)
        files = sorted(files)
        # 优先挑名字短的 (通常是核心循环动作)
        files.sort(key=lambda x: len(x))
        for f in files[:limit]:
            picked.append(f)
        p("[pick] %s: %d/%d -> %s" % (cat, min(limit, len(files)), len(files),
                                      [f.rsplit("/", 1)[-1] for f in files[:limit]]))
    return picked


def build_batches():
    """返回 [(分类, [对象路径])]; 全量模式按分类收集全部动画并幂等跳过已有产物"""
    import os
    full = os.environ.get("GASP_FULL", "") == "1"
    ar = unreal.AssetRegistryHelpers.get_asset_registry()
    batches = []
    if full:
        cats = [c for c in unreal.EditorAssetLibrary.list_assets(GASP_ROOT, False, True)
                if c.rsplit("/", 1)[-1] not in SKIP_CATEGORIES]
        p("[full] mode=FULL categories=%d (skip %s)" % (len(cats), ",".join(sorted(SKIP_CATEGORIES))))
    else:
        cats = ["%s/%s" % (GASP_ROOT, cat) for cat in SAMPLE_PLAN if SAMPLE_PLAN[cat] > 0]
    for cat_dir in cats:
        cat = cat_dir.rsplit("/", 1)[-1]
        limit = None if full else SAMPLE_PLAN.get(cat, 0)
        files = sorted(unreal.EditorAssetLibrary.list_assets(cat_dir, full, False))
        if not full:
            files.sort(key=lambda x: len(x))
            files = files[:limit]
        paths = []
        skipped_existing = 0
        for f in files:
            name = f.rsplit("/", 1)[-1]
            obj_path = f if "." in name else f + "." + name
            if (full and not REGENERATE
                    and unreal.EditorAssetLibrary.does_asset_exist("%s/%s" % (TARGET_ROOT, name))):
                skipped_existing += 1
                continue
            data = ar.get_asset_by_object_path(obj_path)
            if data and data.is_valid():
                paths.append(obj_path)
        p("[batch] %s: %d 个待重定向%s" % (
            cat, len(paths), " (已存在跳过 %d)" % skipped_existing if skipped_existing else ""))
        if paths:
            batches.append((cat, paths))
    # 重名检测: 产物平铺到 TARGET_ROOT, 源目录间同名会互相覆盖 (GASP Y+90 教训)
    from collections import Counter
    global DUP_COUNT
    name_count = Counter(f.rsplit("/", 1)[-1].split(".")[0] for _, ps in batches for f in ps)
    dups = [n for n, c in name_count.items() if c > 1]
    DUP_COUNT = len(dups)
    if dups:
        p("[warn] %d 个重名动画将互相覆盖: %s" % (DUP_COUNT, sorted(dups)[:10]))
    return batches


def run_batch(assets, rtg):
    inputs = unreal.IKRetargetBatchOperationInputs()
    inputs.assets_to_retarget = assets
    inputs.source_mesh = load(MANNY_MESH, "SKM_Manny")
    inputs.target_mesh = load(STD_MESH, "MMD_Standard_Mesh")
    inputs.ik_retarget_asset = rtg
    inputs.target_path = TARGET_ROOT
    # 不覆盖时同名产物会变成 *_1 副本; 重跑修正必须原地覆盖
    inputs.set_editor_property("overwrite_existing_files", True)
    return list(unreal.IKRetargetBatchOperation.run_batch_retarget(inputs))


def verify_sample_motion():
    """抽查一支产物: 统计帧间有姿态变化的骨骼轨道数。0 = 静止(重定向没生效)。"""
    path = "%s/M_Neutral_Walk_Loop_F" % TARGET_ROOT
    a = unreal.load_asset(path)
    if not a:
        return "样本缺失 %s" % path
    al = unreal.AnimationLibrary
    names = list(al.get_animation_track_names(a))
    moving = 0
    for n in names:
        vals = []
        for t in (0.0, 0.7, 1.4, 2.1):
            try:
                tr = al.get_bone_pose_for_time(a, n, t, False)
                r = tr.get_editor_property("rotation")
                v = tr.get_editor_property("translation")
                vals.append((r.x, r.y, r.z, r.w, v.x, v.y, v.z))
            except Exception:
                break
        if len(vals) == 4 and max(
                max(abs(x[k] - vals[0][k]) for k in range(7)) for x in vals[1:]) > 0.001:
            moving += 1
    return "tracks=%d moving=%d %s" % (
        len(names), moving, "OK" if moving > 0 else "FAIL(静止动画)")


def main():
    p("=" * 70)
    p("GASP -> MMD_Standard 重定向 | REGENERATE=%s CHUNK=%d" % (REGENERATE, CHUNK_SIZE))
    # 环境前置检查: 提交内存不足会硬崩 (Python 捕不到)
    # 阈值可用 MV_MIN_COMMIT_GB 覆盖 (与 mv_pipeline.py 口径一致), 默认 8.0
    try:
        min_commit = float(os.environ.get("MV_MIN_COMMIT_GB", "8.0"))
    except (TypeError, ValueError):
        min_commit = 8.0
    try:
        from mv_common import env_check
        if not env_check(min_avail_commit_gb=min_commit):
            p("[err] 环境检查未通过 (阈值 %.2f GB), 中止" % min_commit)
            return
    except ImportError:
        p("[warn] mv_common 不可用, 跳过环境检查")
    if unreal.EditorAssetLibrary.does_directory_exist(TARGET_ROOT):
        p("[note] %s 已存在, 产物将覆盖同名资产" % TARGET_ROOT)

    manny_rig, manny_chains = ensure_manny_ikrig()
    if manny_rig is None:
        return
    std_rig, std_chains = build_std_ikrig()
    if std_rig is None or not std_chains:
        return
    rtg = build_rtg(manny_rig, std_rig)
    if rtg is None:
        return

    picks = build_batches()
    if not picks:
        p("[retarget] 无待重定向动画 (可能全部已存在)")
    ar = unreal.AssetRegistryHelpers.get_asset_registry()
    total_ok = 0
    total_fail = 0
    CHUNK = CHUNK_SIZE  # 大批次易触发引擎崩溃/OOM, 切成小子批
    for cat, paths in picks:
        for ci in range(0, len(paths), CHUNK):
            chunk = paths[ci:ci + CHUNK]
            anim_assets = []
            for f in chunk:
                data = ar.get_asset_by_object_path(f)
                if data and data.is_valid():
                    anim_assets.append(data)
                else:
                    p("[skip] AssetData 无效: %s" % f)
            p("[retarget] %s[%d/%d]: anims=%d" % (
                cat, ci // CHUNK + 1, (len(paths) + CHUNK - 1) // CHUNK, len(anim_assets)))
            if not anim_assets:
                continue
            made = []
            try:
                made = run_batch(anim_assets, rtg)
                total_ok += len(made)
                p("[retarget] %s[%d] 完成: %d" % (cat, ci // CHUNK + 1, len(made)))
            except Exception as e:
                total_fail += len(anim_assets)
                p("[err] run_batch_retarget(%s[%d]): %s" % (cat, ci // CHUNK + 1, e))
            # 只保存本批产物: save_directory(TARGET_ROOT) 每批扫 1879 个资产会拖慢全量重跑
            for d in made:
                try:
                    unreal.EditorAssetLibrary.save_asset(
                        str(d.package_name), only_if_is_dirty=False)
                except Exception as e:
                    p("[warn] save %s: %s" % (d, e))
            p("[save] %s[%d] -> %d assets" % (cat, ci // CHUNK + 1, len(made)))
            flush()
            try:
                unreal.SystemLibrary.collect_garbage()
            except Exception:
                pass
    p("=" * 70)
    try:
        p("[verify] %s" % verify_sample_motion())
    except Exception as e:
        p("[verify] ERR %s" % e)
    p("汇总: 重定向成功 %d, 失败 %d, 重名 %d (重名计入失败)" % (
        total_ok, total_fail, DUP_COUNT))
    p("RESULT: ok=%d bad=%d" % (total_ok, total_fail + DUP_COUNT))
    p("DONE")


main()
with io.open(OUT_FILE, "w", encoding="utf-8") as f:
    f.write("\n".join(OUT_LINES))

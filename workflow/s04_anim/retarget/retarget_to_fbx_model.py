# -*- coding: utf-8 -*-
"""
把已有的 `/Game/Characters/Motions/Retargeted_GASP` 动画绑定到新导入的 FBX 模型骨架。

背景: Blender 导出的 FBX 模型自带 543 骨 Skeleton, 与 1879 支动画所用的
`MMD_Standard_Mesh_Skeleton`(511 骨) 不同, 直接复用会报 "无法将骨骼树与现有骨架合并"。
本脚本新建目标 IKRig + IKRetargeter, 用源 IKR_MMD_Standard 的链定义做映射,
把动画重定向到 FBX 模型的 Skeleton 上。

两个必须处理的坑:
  · 骨名体系不同: 标准骨架用前缀 "左肩/右足首", Blender FBX 骨架用后缀
    "肩_l/足首_r"。直接照抄源链骨名会让四肢链 add_retarget_chain() 返回
    Name("None"), 目标 IKRig 只剩 Spine/Head 两条。
  · RTG 只有 source/target IKRig 而无 retarget op 栈时, run_batch_retarget
    会产出骨架正确但骨骼全静止的动画。必须 add_default_ops() + 逐链校验映射。

默认只重定向 1 支样本动画验证链路; RTG_TO_FBX_FULL=1 时批量跑全部动画(耗时长)。
环境变量:
  RTG_TO_FBX_FULL=1       全量
  RTG_TO_FBX_REGENERATE=1 全量时已存在的产物也重跑(早期静止产物必须用这个修)
  RTG_TO_FBX_CHUNK=N      每个子批动画数(默认 20)
  RTG_TO_FBX_FORCE=1      样本已存在也重跑
  RTG_TO_FBX_SRC_ROOT=... 覆盖源动画目录
  RTG_TO_FBX_DST_ROOT=... 覆盖产物目录

运行 (先关 GUI 编辑器):
  UnrealEditor-Cmd.exe VirtualStudio.uproject -run=pythonscript \
    -script="Scripts/MV/workflow/s04_anim/retarget/retarget_to_fbx_model.py" -nullrhi -unattended -nopause
报告: Saved/MV/Log/<YYYYMMDD>/RTGToFBX_result.txt
"""
import os

import unreal

# 目录重组: 自举上级目录进 sys.path (mv_log/mv_common 仍在 MV 根)
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))))


from mv_log import report_path

SRC_MESH = "/Game/Characters/Rig/MMD/MMD_Standard_Mesh"
SRC_IKRIG = "/Game/Characters/Rig/MMD/IKR_MMD_Standard"
SRC_ANIM_ROOT = os.environ.get("RTG_TO_FBX_SRC_ROOT") or "/Game/Characters/Motions/Retargeted_GASP"
DST_MESH = os.environ.get("RTG_TO_FBX_DST_MESH") or "/Game/Characters/NPR/LanRuo/lanruo_Apose"
# 目标 IKRig / RTG 必须与目标模型一一对应：历史把 Fritia 的产品挂在
# lanruo 的 IKRig/RTG 上（共用一套链），不同骨架体系会静默失配。
# 默认从目标 mesh 资产名派生，可用环境变量显式覆盖（兼容历史 lanruo 路径）。
_DST_NAME = DST_MESH.rsplit("/", 1)[-1]
DST_IKRIG = os.environ.get("RTG_TO_FBX_DST_IKRIG") or \
    "/Game/Characters/Rig/MMD/IKR_FBX_" + _DST_NAME
RTG_PATH = os.environ.get("RTG_TO_FBX_RTG") or \
    "/Game/Characters/Rig/MMD/RTG_Standard_To_FBX_" + _DST_NAME
# 产物目录也随目标模型派生：换模型时若不改，新 IKRig/RTG 会把同名 SAMPLE
# 动画写进同一目录，覆盖上一个模型的产物（独立复核发现）。
TARGET_ROOT = os.environ.get("RTG_TO_FBX_DST_ROOT") or \
    "/Game/Characters/Motions/Retargeted_GASP_To_" + _DST_NAME
SAMPLE = os.environ.get("RTG_TO_FBX_SAMPLE") or "M_Neutral_Walk_Loop_F"
REPORT_NAME = "RTGToFBX_result.txt"
FULL = os.environ.get("RTG_TO_FBX_FULL") == "1"
REGENERATE = os.environ.get("RTG_TO_FBX_REGENERATE") == "1"
CHUNK_SIZE = int(os.environ.get("RTG_TO_FBX_CHUNK", "20"))

L = []


def log(m):
    L.append(str(m))
    unreal.log("[RTG2FBX] %s" % m)


def create(path, cls, factory_name):
    if unreal.EditorAssetLibrary.does_asset_exist(path):
        log("exists %s" % path)
        return unreal.load_asset(path)
    pkg, name = path.rsplit("/", 1)
    unreal.EditorAssetLibrary.make_directory(pkg)
    fac_cls = getattr(unreal, factory_name, None) if factory_name else None
    fac = fac_cls() if fac_cls else None
    obj = unreal.AssetToolsHelpers.get_asset_tools().create_asset(name, pkg, cls, fac)
    log("create %s -> %s (factory=%s)" % (path, "OK" if obj else "FAIL", factory_name))
    return obj


def flush_report():
    """逐批落盘, 命令let 中途崩溃也保留已完成进度。"""
    with open(report_path(REPORT_NAME), "w", encoding="utf-8") as f:
        f.write("\n".join(L))


def to_fbx_bone(name):
    """标准 MMD 骨名 -> Blender FBX 骨架骨名: 左肩 -> 肩_l, 右足首 -> 足首_r。"""
    if name.startswith("左"):
        return name[1:] + "_l"
    if name.startswith("右"):
        return name[1:] + "_r"
    return name


def resolve_target_bone(ctl, src_name):
    """按命名体系翻译骨名; 有效性由 add_retarget_chain 的返回值判定。

    注意: get_ref_pose_transform_of_bone 对不存在的骨名会返回 identity 而不报错,
    不能拿它当存在性判断。躯干/头/中心骨名两套骨架一致, 只有左右四肢需要翻译。
    """
    return to_fbx_bone(src_name)


def motion_check(a):
    """抽查产物是否真的有骨骼运动; 返回 (轨道数, 有运动轨道数)。"""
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
    return len(names), moving


def main():
    log("=" * 60)
    log("retarget GASP -> FBX model | full=%s regenerate=%s chunk=%d" %
        (FULL, REGENERATE, CHUNK_SIZE))
    log("src_anims=%s target=%s" % (SRC_ANIM_ROOT, TARGET_ROOT))
    src_mesh = unreal.load_asset(SRC_MESH)
    src_rig = unreal.load_asset(SRC_IKRIG)
    dst_mesh = unreal.load_asset(DST_MESH)
    log("src_mesh=%s src_rig=%s dst_mesh=%s" % (
        bool(src_mesh), bool(src_rig), bool(dst_mesh)))
    if not (src_mesh and src_rig and dst_mesh):
        log("ERR: 源/目标资产缺失, 终止")
        return

    src_ctl = unreal.IKRigController.get_controller(src_rig)
    # 5.8 的 BoneChain.start_bone/end_bone 是 BoneReference 结构, 直接取不到骨名;
    # 用 controller 的查询接口拿实际骨骼名(Name), 统一转 str。
    chains = []
    for c in src_ctl.get_retarget_chains():
        name = str(c.get_editor_property("chain_name"))
        try:
            s = str(src_ctl.get_retarget_chain_start_bone(name))
            e = str(src_ctl.get_retarget_chain_end_bone(name))
        except Exception as ex:
            log("WARN chain %s bone lookup: %r" % (name, ex))
            continue
        chains.append((name, s, e))
    log("source chains: %s" % chains)

    dst_rig = create(DST_IKRIG, unreal.IKRigDefinition, "IKRigDefinitionFactory")
    if dst_rig is None:
        log("ERR: 目标 IKRig 创建失败")
        return
    dst_ctl = unreal.IKRigController.get_controller(dst_rig)
    ok = False
    for fn in ("set_skeletal_mesh", "set_preview_skeletal_mesh"):
        f = getattr(dst_ctl, fn, None)
        if f:
            try:
                f(dst_mesh)
                log("%s OK" % fn)
                ok = True
                break
            except Exception as e:
                log("WARN %s: %r" % (fn, e))
    if not ok:
        try:
            dst_rig.set_editor_property("preview_skeletal_mesh", dst_mesh)
            log("preview_skeletal_mesh OK")
        except Exception as e:
            log("WARN preview_skeletal_mesh: %r" % e)

    for old in dst_ctl.get_retarget_chains():
        dst_ctl.remove_retarget_chain(str(old.get_editor_property("chain_name")))
    mapped_chains = []
    for name, s, e in chains:
        ts, te = resolve_target_bone(dst_ctl, s), resolve_target_bone(dst_ctl, e)
        if not (ts and te):
            log("ERR chain %s 骨名无法映射: %s/%s" % (name, s, e))
            continue
        # UE5.8: 失败时返回 Name("None") 而不抛异常, 必须按返回值判定
        try:
            r = dst_ctl.add_retarget_chain(name, ts, te, str(name) + "_goal")
        except Exception as ex:
            log("ERR chain %s add: %r" % (name, ex))
            continue
        if str(r) != name:
            log("ERR chain %s add returned %r (%s -> %s)" % (name, r, ts, te))
            continue
        mapped_chains.append((name, ts, te))
        log("chain %-9s %s -> %s OK" % (name, ts, te))
    if len(mapped_chains) != len(chains):
        log("ERR: 目标链只建成 %d/%d, 中止 (缺链会产出静止动画)" %
            (len(mapped_chains), len(chains)))
        return
    root = resolve_target_bone(dst_ctl, "センター")
    try:
        dst_ctl.set_retarget_root(root or "センター")
        log("retarget root=%s" % (root or "センター"))
    except Exception as ex:
        log("WARN set_retarget_root: %r" % ex)
    unreal.EditorAssetLibrary.save_asset(DST_IKRIG, only_if_is_dirty=False)
    log("target chains: %s" % [
        str(c.get_editor_property("chain_name")) for c in dst_ctl.get_retarget_chains()])

    rtg = create(RTG_PATH, unreal.IKRetargeter, "IKRetargeterFactory")
    if rtg is None:
        log("ERR: RTG 创建失败")
        return
    rtg.set_editor_property("source_ik_rig_asset", src_rig)
    rtg.set_editor_property("target_ik_rig_asset", dst_rig)
    try:
        rtg_ctl = unreal.IKRetargeterController.get_controller(rtg)
        # 关键: 没有 retarget op 栈时 run_batch_retarget 会产出骨架正确但全静止的动画
        if rtg_ctl.get_num_retarget_ops() == 0:
            rtg_ctl.add_default_ops()
            log("add_default_ops -> %d ops" % rtg_ctl.get_num_retarget_ops())
        if rtg_ctl.get_num_retarget_ops() == 0:
            log("ERR: RTG op 栈为空, 中止")
            return
        bad = []
        for name, _, _ in mapped_chains:
            try:
                rtg_ctl.set_source_chain(name, name)
            except Exception as ex:
                log("WARN set_source_chain %s: %r" % (name, ex))
            got = rtg_ctl.get_source_chain(name)
            if str(got) != name:
                bad.append("%s->%s" % (name, got))
        log("chain mappings bad=%s" % bad)
        if bad:
            log("ERR: 链映射未生效, 中止")
            return
    except Exception as ex:
        log("ERR rtg controller: %r" % ex)
        return
    unreal.EditorAssetLibrary.save_asset(RTG_PATH, only_if_is_dirty=False)

    unreal.EditorAssetLibrary.make_directory(TARGET_ROOT)
    if FULL:
        names = [f.rsplit("/", 1)[-1].split(".")[0] for f in
                 unreal.EditorAssetLibrary.list_assets(SRC_ANIM_ROOT, True, False)]
        names = sorted(set(names))
        paths = ["%s/%s.%s" % (SRC_ANIM_ROOT, n, n) for n in names
                 if REGENERATE or not unreal.EditorAssetLibrary.does_asset_exist(
                     "%s/%s" % (TARGET_ROOT, n))]
        log("full mode: src=%d pending=%d" % (len(names), len(paths)))
    else:
        # 幂等: 已重定向过就跳过, 否则 UE 会自动加 _F1 之类后缀
        if (unreal.EditorAssetLibrary.does_asset_exist("%s/%s" % (TARGET_ROOT, SAMPLE))
                and os.environ.get("RTG_TO_FBX_FORCE") != "1"):
            paths = []
            log("样本动画已存在, 跳过 (RTG_TO_FBX_FORCE=1 可强制重跑)")
        else:
            paths = ["%s/%s.%s" % (SRC_ANIM_ROOT, SAMPLE, SAMPLE)]
    batches = [paths[i:i + CHUNK_SIZE] for i in range(0, len(paths), CHUNK_SIZE)]

    ar = unreal.AssetRegistryHelpers.get_asset_registry()
    total = 0
    for bi, batch in enumerate(batches):
        if not batch:
            continue
        inp = unreal.IKRetargetBatchOperationInputs()
        inp.assets_to_retarget = [d for d in
                                  (ar.get_asset_by_object_path(x) for x in batch)
                                  if d is not None and d.is_valid()]
        if not inp.assets_to_retarget:
            log("[batch %d/%d] 无有效 AssetData, 跳过" % (bi + 1, len(batches)))
            continue
        inp.source_mesh = src_mesh
        inp.target_mesh = dst_mesh
        inp.ik_retarget_asset = rtg
        inp.target_path = TARGET_ROOT
        # 不覆盖时同名产物会变成 *_1 副本; 修正静止产物必须原地覆盖
        inp.set_editor_property("overwrite_existing_files", True)
        made = []
        try:
            made = list(unreal.IKRetargetBatchOperation.run_batch_retarget(inp))
            total += len(made)
            log("[batch %d/%d] -> %d results" % (bi + 1, len(batches), len(made)))
        except Exception as ex:
            log("ERR run_batch_retarget[%d]: %r" % (bi, ex))
        # 只保存本批产物, 避免全量时每批扫整个目录
        for d in made:
            try:
                unreal.EditorAssetLibrary.save_asset(str(d.package_name), only_if_is_dirty=False)
            except Exception as ex:
                log("WARN save %s: %r" % (d, ex))
        unreal.SystemLibrary.collect_garbage()
        flush_report()

    out = unreal.load_asset("%s/%s.%s" % (TARGET_ROOT, SAMPLE, SAMPLE))
    if out:
        skel = out.get_editor_property("skeleton")
        want = dst_mesh.get_editor_property("skeleton")
        tracks, moving = motion_check(out)
        log("[verify] anim=%s length=%s skeleton=%s" % (
            out.get_class().get_name(),
            out.get_editor_property("sequence_length"), skel.get_path_name()))
        log("[verify] matches FBX model skeleton: %s" % (
            skel.get_path_name() == want.get_path_name()))
        log("[verify] tracks=%d moving=%d %s" % (
            tracks, moving, "OK" if moving > 0 else "FAIL(静止动画)"))
    else:
        log("[verify] MISSING: %s/%s" % (TARGET_ROOT, SAMPLE))
    log("[bind] 把该目录下的动画挂到 %s 的动画轨即可" % DST_MESH)
    log("total retargeted=%d" % total)
    log("=" * 60)


try:
    main()
except Exception as e:
    import traceback
    log("FATAL: %r" % e)
    log(traceback.format_exc())
finally:
    out = report_path(REPORT_NAME)
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(L))
    unreal.log("[RTG2FBX] report -> %s" % out)

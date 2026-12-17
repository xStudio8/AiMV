# -*- coding: utf-8 -*-
"""
M2U 动作 → VRM4U 骨架 混流工具（骨骼名比对 + IK 轨清理 + 批量重定向）

流程:
  A. 校验资产存在
  B. 骨骼名比对: M2U 动画的骨骼轨 vs MMD 标准骨骼全集, 报告缺失项
     (优先尝试 anim.get_bone_track_names(), 5.8 不可用时降级为标准骨探针)
  C. 静止 MMD IK 骨轨清理 (与 fix_dance_ik.py 同逻辑: 键数<=1 视为静止)
  D. 批量重定向: IKRetargetBatchOperation.run_batch_retarget
     仅当 -RTG 参数给出且骨骼名比对发现差异时执行;
     骨骼完全同名时跳过重定向(直接 ABP_Post 复用动画, 零成本)

运行 (先关闭 GUI 编辑器):
  UnrealEditor-Cmd.exe <uproject> -run=pythonscript -script="<本文件>" \
    -SOURCE_MESH="/Game/Character/M2U源/Mesh" \
    -TARGET_MESH="/Game/Character/LanRuo/lanruo_Apose" \
    -RTG="/Game/Character/LanRuo/Rig/RTG_lanruo_Apose" \
    -TARGET_PATH="/Game/Characters/Motions/Retargeted" \
    -ANIMS="/Game/MV/Motions/侠客行/侠客行-all,/Game/MV/Motions/侠客行/侠客行" \
    -unattended -nopause

输出报告: Saved/MV/Log/<YYYYMMDD>/retarget_m2u_to_vrm_result.txt

⚠ 定性说明 (PoC, 默认拒绝执行): 本脚本为早期 PoC，不能作为迁移入口。
  1) migrate 路线原缺静止陷阱契约（add_default_ops / op 栈空检查 /
     逐链 set_source_chain / 产物 moving 抽查），会产出骨架正确但全静止的动画。
  2) ensure_ik_rig / ensure_retargeter 使用的
     unreal.EditorAssetLibrary.create_asset 在 UE 5.8 已移除，直接跑必失败。
  3) 现在默认拒绝执行（非 ACTIVE 路线，与 pipelines/wuwa/wuwa_pipeline.py ROUTES 同约定）；
     确需调试须显式 M2U_VRM_ALLOW_POC=1，且会补齐静止陷阱契约检查。
  正式迁移请改走 retarget/retarget_gasp_to_standard.py 的已验证路径。
"""

# 路线守卫：防止有人把本文档警示过的 PoC 当迁移入口，产出「成功但静止」的假 PASS
# os 在下方 import，故环境变量必须在函数内读取（模块加载期不依赖任何名字），
# 否则 -run=pythonscript 直接加载本文件会 NameError，守卫根本不可达。
def _poc_guard():
    import os as _os
    if _os.environ.get("M2U_VRM_ALLOW_POC") == "1":
        import unreal as _u
        _u.log_warning("[M2U2VRM] PoC 强制放行（仅调试），产物不可作为交付证据")
        return
    import unreal as _u
    _u.log_error("[M2U2VRM] 已拒绝执行：本脚本是未验证 PoC，"
                 "静止陷阱契约与 UE5.8 API 均不达标。"
                 "正式迁移请用 retarget_gasp_to_standard.py；"
                 "仅调试可设 M2U_VRM_ALLOW_POC=1。")
    raise SystemExit(2)

import io
import os

import unreal

# 目录重组: 自举上级目录进 sys.path (mv_log/mv_common 仍在 MV 根)
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))))


from mv_log import report_path
OUT = report_path("retarget_m2u_to_vrm_result.txt")
lines = []


def p(s):
    lines.append(str(s))
    print("[M2U2VRM] %s" % s)


def flush():
    with io.open(OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


# MMD 标准骨骼全集 (探针用, 与 probe_dance.py 保持一致的命名口径)
MMD_BONES = [
    "全ての親", "センター", "グルーブ", "腰", "上半身", "上半身2", "首", "頭",
    "左肩", "左腕", "左腕捩", "左ひじ", "左手捩", "左手首",
    "右肩", "右腕", "右腕捩", "右ひじ", "右手捩", "右手首",
    "左足", "左ひざ", "左足首", "左つま先",
    "右足", "右ひざ", "右足首", "右つま先",
    "左足ＩＫ", "右足ＩＫ", "左つま先ＩＫ", "右つま先ＩＫ",
    "左足IK", "右足IK", "左足IK親", "右足IK親", "操作中心",
]


def parse_args():
    (tokens, switches, params) = unreal.SystemLibrary.parse_command_line(
        unreal.SystemLibrary.get_command_line())
    params = {k: v.strip('"') for k, v in params.items()}
    cfg = {
        "mode": params.get("Mode", "Compare"),        # Compare=比对+清理+重定向; Migrate=迁移到标准骨架
        "source_mesh": params.get("SourceMesh", ""),
        "target_mesh": params.get("TargetMesh", ""),
        "rtg": params.get("RTG", ""),
        "target_path": params.get("TargetPath", "/Game/Characters/Motions/Retargeted"),
        "anims": [a for a in params.get("Anims", "").split(",") if a],
        "standard_mesh": params.get("StandardMesh", "/Game/Rig/MMD_Standard/MMD_Standard_Mesh"),
        "rig_dir": params.get("RigDir", "/Game/Rig/MMD_Standard"),
    }
    return cfg


def load(path, kind):
    if not path:
        return None
    asset = unreal.EditorAssetLibrary.load_asset(path)
    if not asset:
        p("  [缺失] %s: %s" % (kind, path))
    return asset


def get_anim_skeleton_path(anim):
    try:
        skel = anim.get_editor_property("skeleton")
        return skel.get_path_name() if skel else None
    except Exception:
        return None


def step_compare(anims, target_mesh):
    p("=" * 60)
    p("B. 骨架资产比对 (5.8 无 AnimationLibrary, 改判骨架资产异同)")
    all_ok = True
    tskel = None
    if target_mesh:
        tm = load(target_mesh, "目标网格")
        if tm:
            tskel = get_anim_skeleton_path(tm)
            p("  目标网格骨架: %s" % tskel)
    for path in anims:
        anim = load(path, "动画")
        if not anim:
            all_ok = False
            continue
        askel = get_anim_skeleton_path(anim)
        p("  %s" % path)
        p("    动画骨架: %s" % (askel or "未知"))
        if tskel and askel:
            if askel == tskel:
                p("    → 与目标骨架相同, 直接播放, 无需重定向")
            else:
                all_ok = False
                p("    → 与目标骨架不同, 需重定向")
        else:
            all_ok = False
            p("    → 骨架未知, 建议人工核对")
    p("  结论: %s" % ("骨架一致, 无需重定向" if all_ok else "存在差异, 走重定向"))
    return all_ok


def step_clean_ik_tracks(anims):
    p("=" * 60)
    p("C. 静止 MMD IK 骨轨清理")
    if not hasattr(unreal, "AnimationLibrary"):
        p("  [跳过] unreal.AnimationLibrary 在 5.8 已移除, 请在编辑器里用")
        p("         unreal.AnimationBlueprintLibrary.remove_bone_animation 手动清理")
        return
    ik_bones = ["操作中心", "左足ＩＫ", "右足ＩＫ", "左足ik親", "右足ik親",
                "左つま先ＩＫ", "右つま先ＩＫ", "左足ＩＫＬ", "右足ＩＫＲ",
                "左足IK", "右足IK", "左足IK親", "右足IK親"]
    for path in anims:
        anim = load(path, "动画")
        if not anim:
            continue
        removed = []
        for bone in ik_bones:
            try:
                keys = unreal.AnimationLibrary.get_position_keys(anim, bone)
            except Exception:
                continue
            if len(keys) <= 1:
                try:
                    unreal.AnimationLibrary.remove_bone_track(anim, bone)
                    removed.append("%s(静止,%d帧)" % (bone, len(keys)))
                except Exception as e:
                    p("    remove %s 失败: %s" % (bone, e))
        if removed:
            unreal.EditorAssetLibrary.save_asset(path, only_if_is_dirty=True)
        p("  %s: 删除 %s" % (path, removed or "无"))


def assert_not_still(retargeter, source_rig=None):
    """静止陷阱契约（AGENTS.md 铁律）：op 栈 + 逐链映射缺一即阻断。

    两条 batch 分支（Compare/Migrate）都必须过这一关，否则会产出
    「骨架正确但骨骼全静止」的动画。失败显式非零退出。
    """
    try:
        rc = unreal.IKRetargeterController.get_controller(retargeter)
        if rc.get_num_retarget_ops() == 0:
            rc.add_default_ops()
        p("  retarget ops=%d" % rc.get_num_retarget_ops())
        if rc.get_num_retarget_ops() == 0:
            p("  FATAL op 栈为空，拒绝产出静止动画")
            raise SystemExit(1)
        if source_rig is None:
            src = rc.get_editor_property("source_ik_rig_asset") if hasattr(
                rc, "get_editor_property") else None
            source_rig = src
        if source_rig is not None:
            sc = unreal.IKRigController.get_controller(source_rig)
            chain_names = [str(c.get_editor_property("chain_name"))
                           for c in sc.get_retarget_chains()]
            bad = []
            for cn in chain_names:
                try:
                    if str(rc.set_source_chain(cn, cn)) == "None":
                        bad.append(cn)
                except Exception:
                    bad.append(cn)
            p("  src chains=%d bad=%s" % (len(chain_names), bad or "无"))
            if bad or not chain_names:
                p("  FATAL 链映射失败或源 IKRig 无链，拒绝产出静止动画: %s" % bad)
                raise SystemExit(1)
        else:
            p("  FATAL 无法取得源 IKRig，静止陷阱契约不可判定")
            raise SystemExit(1)
    except SystemExit:
        raise
    except Exception as e:
        p("  FATAL 静止陷阱契约检查失败: %r" % e)
        raise SystemExit(1)


def step_batch_retarget(cfg):
    p("=" * 60)
    p("D. 批量重定向 (IKRetargetBatchOperation)")
    if not cfg["rtg"]:
        p("  未提供 -RTG, 跳过")
        return
    retargeter = load(cfg["rtg"], "IKRetargeter")
    source = load(cfg["source_mesh"], "源骨架网格")
    target = load(cfg["target_mesh"], "目标骨架网格")
    if not (retargeter and source and target):
        p("  资产不全, 跳过")
        return
    # Compare（默认）分支原本没有 add_default_ops / 逐链校验，放行 PoC 后
    # 仍会产出静止动画；两条分支统一过同一契约。
    _src_rig = None
    try:
        _src_rig = unreal.IKRetargeterController.get_controller(
            retargeter).get_editor_property("source_ik_rig_asset")
    except Exception as e:
        p("  源 IKRig 读取失败: %r" % e)
    assert_not_still(retargeter, _src_rig)

    asset_registry = unreal.AssetRegistryHelpers.get_asset_registry()
    anim_assets = []
    for path in cfg["anims"]:
        data = asset_registry.get_asset_by_object_path(path)
        if data and not data.is_valid():
            data = None
        if not data:
            data = asset_registry.get_asset_by_object_path(path + "." + path.rsplit("/", 1)[-1])
        if data and data.is_valid():
            anim_assets.append(data)
        else:
            p("  [跳过] 未找到 AssetData: %s" % path)
    if not anim_assets:
        p("  无可重定向动画, 跳过")
        return

    inputs = unreal.IKRetargetBatchOperationInputs()
    inputs.assets_to_retarget = anim_assets
    inputs.source_mesh = source
    inputs.target_mesh = target
    inputs.ik_retarget_asset = retargeter
    inputs.target_path = cfg["target_path"]
    # 工程约定: 原地覆盖, 不产生 *_1 副本
    inputs.set_editor_property("overwrite_existing_files", True)

    try:
        results = unreal.IKRetargetBatchOperation.run_batch_retarget(inputs)
        p("  重定向完成, 产出 %d 个动画:" % len(results))
        for data in results:
            p("    %s" % data.to_string())
    except Exception as e:
        p("  run_batch_retarget 失败: %s" % e)
        p("  (请核对 RTG 的源/目标 IK Rig 是否已指到正确的网格)")


def ensure_ik_rig(path, mesh):
    """IK Rig 资产不存在则创建并绑定预览网格 (骨架由网格隐式确定)"""
    rig = load(path, "IKRig")
    if rig:
        return rig
    if not unreal.EditorAssetLibrary.does_asset_exist(path):
        rig = unreal.EditorAssetLibrary.create_asset(
            path.rsplit("/", 1)[-1], path.rsplit("/", 1)[0], unreal.IKRigDefinition)
        if not rig:
            p("  创建 IKRig 失败: %s" % path)
            return None
    try:
        rig.set_editor_property("preview_mesh", mesh)
        unreal.EditorAssetLibrary.save_asset(path, only_if_is_dirty=True)
        p("  IKRig 就绪: %s (预览网格=%s)" % (path, mesh.get_path_name()))
    except Exception as e:
        p("  绑定预览网格失败 %s: %s" % (path, e))
        return None
    return rig


def ensure_retargeter(path, source_rig, target_rig):
    """Retargeter 资产不存在则创建并指定源/目标 IK Rig"""
    retargeter = load(path, "IKRetargeter")
    if retargeter:
        return retargeter
    retargeter = unreal.EditorAssetLibrary.create_asset(
        path.rsplit("/", 1)[-1], path.rsplit("/", 1)[0], unreal.IKRetargeter)
    if not retargeter:
        p("  创建 IKRetargeter 失败: %s" % path)
        return None
    try:
        retargeter.set_editor_property("source_ik_rig_asset", source_rig)
        retargeter.set_editor_property("target_ik_rig_asset", target_rig)
        unreal.EditorAssetLibrary.save_asset(path, only_if_is_dirty=True)
        p("  IKRetargeter 就绪: %s" % path)
    except Exception as e:
        p("  指定源/目标 IK Rig 失败: %s" % e)
        return None
    return retargeter


def step_migrate_to_standard(cfg):
    p("=" * 60)
    p("D2. 迁移到标准骨架 (M2U 骨架 → %s)" % cfg["standard_mesh"])
    src_mesh = load(cfg["source_mesh"], "源网格")
    std_mesh = load(cfg["standard_mesh"], "标准网格")
    if not (src_mesh and std_mesh):
        p("  资产不全, 跳过")
        return

    src_rig = ensure_ik_rig(cfg["rig_dir"] + "/IKRig_Source", src_mesh)
    std_rig = ensure_ik_rig(cfg["rig_dir"] + "/IKRig_Standard", std_mesh)
    retargeter = ensure_retargeter(
        cfg["rig_dir"] + "/RTG_Standard", src_rig, std_rig)
    if not (src_rig and std_rig and retargeter):
        p("  Rig 资产不全, 跳过 (可在编辑器里手工补链后重跑)")
        return

    # 静止陷阱契约与 Compare 分支共用同一实现，避免两套检查漂移
    assert_not_still(retargeter, src_rig)

    asset_registry = unreal.AssetRegistryHelpers.get_asset_registry()
    anim_assets = []
    for path in cfg["anims"]:
        data = asset_registry.get_asset_by_object_path(path)
        if data and data.is_valid():
            anim_assets.append(data)
        else:
            p("  [跳过] 未找到 AssetData: %s" % path)
    if not anim_assets:
        p("  无可迁移动画, 跳过")
        return

    inputs = unreal.IKRetargetBatchOperationInputs()
    inputs.assets_to_retarget = anim_assets
    inputs.source_mesh = src_mesh
    inputs.target_mesh = std_mesh
    inputs.ik_retarget_asset = retargeter
    inputs.target_path = cfg["target_path"]
    # 工程约定: 原地覆盖, 不产生 *_1 副本
    inputs.set_editor_property("overwrite_existing_files", True)
    try:
        results = unreal.IKRetargetBatchOperation.run_batch_retarget(inputs)
        p("  迁移完成, 产出 %d 个动画:" % len(results))
        for data in results:
            p("    %s" % data.to_string())
    except Exception as e:
        p("  run_batch_retarget 失败: %s" % e)
        p("  (两侧骨架骨骼名相同时, 若报链映射错误, 请在编辑器 Retargeter 里")
        p("   手工建 Spine/Arm/Leg 链后重跑; 同名骨架通常零链也能拷贝)")


def main():
    _poc_guard()
    cfg = parse_args()
    p("retarget_m2u_to_vrm 结果报告 (Mode=%s)" % cfg["mode"])
    p("配置: %s" % cfg)

    p("=" * 60)
    p("A. 资产校验")
    for key in ("source_mesh", "target_mesh", "rtg"):
        if cfg[key]:
            load(cfg[key], key)

    if cfg["mode"].lower() == "migrate":
        step_migrate_to_standard(cfg)
    else:
        same_names = step_compare(cfg["anims"], cfg["target_mesh"])
        step_clean_ik_tracks(cfg["anims"])
        if not same_names:
            step_batch_retarget(cfg)
        else:
            p("=" * 60)
            p("D. 跳过重定向 (骨架一致, 动画可直接在目标骨架播放)")

    p("=" * 60)
    p("done")
    flush()


main()

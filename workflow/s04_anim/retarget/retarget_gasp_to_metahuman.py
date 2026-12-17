# -*- coding: utf-8 -*-
"""模块说明: GASP 动画 (SKM_Manny_Skeleton) -> MetaHuman 骨架 (m/f_med_nrw) 批量重定向。

复用官方自带 RTG_MetaHuman_m_med_nrw / RTG_MetaHuman_f_med_nrw (含链映射与 op 栈),
按 retarget_gasp_to_standard.py 的批次+GC 模式执行, 产物落:
  /Game/Characters/Motions/Retargeted_GASP_To_MetaHuman_M
  /Game/Characters/Motions/Retargeted_GASP_To_MetaHuman_F

运行方式 (GUI 编辑器 Python 控制台 或 -run=pythonscript 命令行):
    exec(open(r'<工程>/Scripts/MV/workflow/s04_anim/retarget/retarget_gasp_to_metahuman.py',
              encoding='utf-8').read())
环境变量:
    GASP_FULL=1        全量重定向 (默认抽样)
    MH_SKIP_F=1        跳过女性骨架 (只有男性角色时)
    MH_SKIP_M=1        跳过男性骨架
"""
import io
import os
import sys
import time

import unreal

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__))))))

try:
    from mv_log import report_path
    _HAS_MVLOG = True
except ImportError:
    report_path = None
    _HAS_MVLOG = False

GASP_ROOT = "/Game/Animations/GASP/Animations"
MANNY_MESH = "/Game/Characters/Mannequins/Meshes/SKM_Manny"
OUT = []          # 日志行缓冲
DUP_COUNT = 0

# 官方重定向资产 + 目标身体网格 (MetaHuman 公共骨架)
RTG_M = "/Game/MetaHumans/Common/Common/Animation/Retargeting/RTG_MetaHuman_m_med_nrw"
RTG_F = "/Game/MetaHumans/Common/Common/Animation/Retargeting/RTG_MetaHuman_f_med_nrw"
MESH_M = "/Game/MetaHumans/Judge/Male/Medium/NormalWeight/Body/m_med_nrw_body"
MESH_F = "/Game/MetaHumans/Common/Female/Medium/NormalWeight/Body/f_med_nrw_body"
TARGET_ROOT_M = "/Game/Characters/Motions/Retargeted_GASP_To_MetaHuman_M"
TARGET_ROOT_F = "/Game/Characters/Motions/Retargeted_GASP_To_MetaHuman_F"

# 抽样模式: 分类 -> 数量 (与 retarget_gasp_to_standard 口径一致)
SAMPLE_PLAN = {"Locomotion": 10, "Idle": 10, "Dance": 10}
CHUNK_SIZE = 20
SKIP_CATEGORIES = {"AimOffset", "LookAtPOI", "ExperimentalStateMachineData", "Poses"}


def p(msg):
    OUT.append(str(msg))
    print("[MH-RETARGET] %s" % msg)
    try:
        unreal.log("[MH-RETARGET] %s" % msg)  # commandlet 下 print 不进引擎日志
    except Exception:
        pass


def _out_path():
    if _HAS_MVLOG and report_path is not None:
        return report_path("retarget_gasp_to_metahuman.out", stage="s04_anim")
    from contract.paths import SAVED_MV
    return os.path.join(SAVED_MV, "Log", time.strftime("%Y%m%d"), "s04_anim",
                        "retarget_gasp_to_metahuman.out")


def flush():
    try:
        path = _out_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with io.open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(OUT))
    except Exception:
        pass


def load(path, label):
    a = unreal.load_asset(path)
    if a is None:
        p("[err] load %s failed: %s" % (label, path))
    return a


def pick_anims():
    """抽样模式: 每分类取名字最短的前 N 支; 全量模式: 除跳过分类外全部。"""
    full = os.environ.get("GASP_FULL", "") == "1"
    picked = []
    if full:
        cats = [c for c in unreal.EditorAssetLibrary.list_assets(GASP_ROOT, False, True)
                if c.rsplit("/", 1)[-1] not in SKIP_CATEGORIES]
        p("[full] mode=FULL categories=%d" % len(cats))
        for cat_dir in cats:
            picked.append((cat_dir.rsplit("/", 1)[-1],
                           sorted(unreal.EditorAssetLibrary.list_assets(cat_dir, True, False))))
    else:
        for cat, limit in SAMPLE_PLAN.items():
            cat_dir = "%s/%s" % (GASP_ROOT, cat)
            if not unreal.EditorAssetLibrary.does_directory_exist(cat_dir):
                p("[warn] 分类目录缺失: %s" % cat_dir)
                continue
            files = sorted(unreal.EditorAssetLibrary.list_assets(cat_dir, False, False))
            files.sort(key=lambda x: len(x))
            picked.append((cat, files[:limit]))
            p("[pick] %s: %d/%d" % (cat, min(limit, len(files)), len(files)))
    return picked


def run_batch(assets, rtg, target_mesh, target_path):
    inputs = unreal.IKRetargetBatchOperationInputs()
    inputs.assets_to_retarget = assets
    inputs.source_mesh = load(MANNY_MESH, "SKM_Manny")
    inputs.target_mesh = load(target_mesh, "MetaHuman body")
    inputs.ik_retarget_asset = rtg
    inputs.target_path = target_path
    # 不覆盖时同名产物会变成 *_1 副本; 重跑修正必须原地覆盖
    inputs.set_editor_property("overwrite_existing_files", True)
    return list(unreal.IKRetargetBatchOperation.run_batch_retarget(inputs))


def retarget_lane(rtg_path, target_mesh, target_root, picks, tag):
    global DUP_COUNT
    rtg = load(rtg_path, "RTG_%s" % tag)
    if rtg is None:
        return 0, 0
    if not unreal.EditorAssetLibrary.does_directory_exist(target_root):
        unreal.EditorAssetLibrary.make_directory(target_root)
    ar = unreal.AssetRegistryHelpers.get_asset_registry()
    total_ok = total_fail = 0
    for cat, paths in picks:
        for ci in range(0, len(paths), CHUNK_SIZE):
            chunk = paths[ci:ci + CHUNK_SIZE]
            anim_assets = []
            for f in chunk:
                data = ar.get_asset_by_object_path(f)
                if data and data.is_valid():
                    anim_assets.append(data)
            if not anim_assets:
                continue
            p("[retarget][%s] %s[%d/%d]: anims=%d" % (
                tag, cat, ci // CHUNK_SIZE + 1,
                (len(paths) + CHUNK_SIZE - 1) // CHUNK_SIZE, len(anim_assets)))
            try:
                made = run_batch(anim_assets, rtg, target_mesh, target_root)
                total_ok += len(made)
            except Exception as e:
                total_fail += len(anim_assets)
                p("[err][%s] run_batch(%s[%d]): %s" % (tag, cat, ci // CHUNK_SIZE + 1, e))
                made = []
            for d in made:
                try:
                    unreal.EditorAssetLibrary.save_asset(
                        str(d.package_name), only_if_is_dirty=False)
                except Exception as e:
                    p("[warn] save %s: %s" % (d, e))
            try:
                unreal.SystemLibrary.collect_garbage()
            except Exception:
                pass
    p("[lane:%s] ok=%d fail=%d" % (tag, total_ok, total_fail))
    return total_ok, total_fail


def main():
    p("=" * 70)
    p("GASP -> MetaHuman 重定向 | GASP_FULL=%s" % (os.environ.get("GASP_FULL", "") == "1"))
    if load(MANNY_MESH, "SKM_Manny") is None:
        flush()
        return
    lanes = []
    if os.environ.get("MH_SKIP_M", "") != "1":
        lanes.append(("M", RTG_M, MESH_M, TARGET_ROOT_M))
    if os.environ.get("MH_SKIP_F", "") != "1":
        lanes.append(("F", RTG_F, MESH_F, TARGET_ROOT_F))
    if not lanes:
        p("[err] MH_SKIP_M 与 MH_SKIP_F 同时设置, 无可执行通道")
        return
    picks = pick_anims()
    if not picks:
        p("[err] 未取到任何源动画, 中止")
        return
    grand_ok = grand_fail = 0
    for tag, rtg, mesh, root in lanes:
        ok, fail = retarget_lane(rtg, mesh, root, picks, tag)
        grand_ok += ok
        grand_fail += fail
    p("=" * 70)
    p("RESULT: ok=%d bad=%d" % (grand_ok, grand_fail))
    p("DONE")
    flush()
    if _HAS_MVLOG:
        try:
            from mv_log import write_report
            write_report("retarget_gasp_to_metahuman.txt", "\n".join(OUT))
        except Exception as e:
            p("[warn] 报告落盘失败: %s" % e)


main()

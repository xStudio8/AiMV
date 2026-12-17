# -*- coding: utf-8 -*-
"""s04 角色动画: 源动画重定向 (owner: mv_pipeline_ue.py)。"""
import os
import sys

_SETUP = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _SETUP not in sys.path:
    sys.path.insert(0, _SETUP)

import unreal  # noqa: E402

from mv_common import load_asset_safe, log, step  # noqa: E402


@step("retarget source anims (same skeleton -> skip)")
def retarget_anims(cfg):
    """源/目标骨架相同则直接返回; 否则经 RTARGETER 批量重定向, 返回可用动画路径列表"""
    anims = list(cfg.get("DANCE_ANIMS") or [])
    if not anims:
        raise RuntimeError("DANCE_ANIMS 为空")
    src = cfg.get("SOURCE_MESH")
    if not src or src == cfg["CHAR_MESH"]:
        log("same-skeleton workflow, retarget skipped (%d anims)" % len(anims))
        return anims
    # 异骨架: 重定向
    out_path = cfg["RETARGETED_PATH"]
    out = ["%s/%s" % (out_path, p.rsplit("/", 1)[-1]) for p in anims]
    if all(unreal.EditorAssetLibrary.does_asset_exist(x) for x in out):
        log("重定向产物已存在, 跳过")
        return out
    if not (cfg.get("RTARGETER") and unreal.EditorAssetLibrary.does_asset_exist(cfg["RTARGETER"])):
        raise RuntimeError("异骨架重定向需要 RTARGETER (编辑器建好骨链后填路径)")
    src_mesh = load_asset_safe(src, "源网格")
    tgt_mesh = load_asset_safe(cfg["CHAR_MESH"], "目标网格")
    ar = unreal.AssetRegistryHelpers.get_asset_registry()
    src_assets = []
    for p in anims:
        data = ar.get_asset_by_object_path(p)
        if not (data and data.is_valid()):
            data = ar.get_asset_by_object_path(p + "." + p.rsplit("/", 1)[-1])
        if data and data.is_valid():
            src_assets.append(data)
    if not src_assets:
        raise RuntimeError("无可用源动画")
    inputs = unreal.IKRetargetBatchOperationInputs()
    inputs.assets_to_retarget = src_assets
    inputs.source_mesh = src_mesh
    inputs.target_mesh = tgt_mesh
    inputs.ik_retarget_asset = unreal.EditorAssetLibrary.load_asset(cfg["RTARGETER"])
    inputs.target_path = out_path
    unreal.IKRetargetBatchOperation.run_batch_retarget(inputs)
    if unreal.EditorAssetLibrary.does_directory_exist(out_path):
        unreal.EditorAssetLibrary.save_directory(out_path, True)
    out = [x for x in out if unreal.EditorAssetLibrary.does_asset_exist(x)]
    dropped = len(src_assets) - len(out)
    if dropped > 0:
        log("WARN: %d 个源动画重定向后无产物(已剔除, 检查 RTARGETER 骨链)" % dropped)
    if not out:
        raise RuntimeError("重定向产出为空(检查 RTARGETER 骨链)")
    log("重定向完成: %d 个动画 -> %s" % (len(out), out_path))
    return out

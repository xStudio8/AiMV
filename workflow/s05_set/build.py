# -*- coding: utf-8 -*-
"""s05 场景资产: 舞台复制 / 场景加载 (owner: setup_mv_project.py + mv_pipeline_sections_fill.py)。

注意: _spawn_actors / clear_character_bindings 未迁入 (常量与 log 跨源), 见 M2 报告。
"""
import os
import sys

_SETUP = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _SETUP not in sys.path:
    sys.path.insert(0, _SETUP)

import traceback  # noqa: E402

import unreal  # noqa: E402

from mv_common import load_level, step  # noqa: E402
from mv_paths import scene, stage_base, stage_map_for  # noqa: E402
from workflow._runner.ue_helpers import log  # noqa: E402


MV_ROOT = "/Game/MV"


def _disk_umap(game_path):
    """把 /Game/A/B 转成磁盘 Content/A/B.umap。"""
    if not game_path.startswith("/Game/"):
        raise ValueError("非 /Game 路径不能转磁盘 umap: %s" % game_path)
    parts = game_path[len("/Game/"):].split("/")
    return os.path.join(unreal.Paths.project_content_dir(), *parts) + ".umap"


def duplicate_stage(song_id=None):
    """从官方 Virtual Studio Kit 基底复制正式舞台；源资产只读，不覆盖现有副本。"""
    src_map = stage_base(song_id)
    dst_map = stage_map_for(song_id)
    if unreal.EditorAssetLibrary.does_asset_exist(dst_map):
        log("stage map already exists, skip: %s (base=%s)" % (dst_map, src_map))
        return True
    try:
        if unreal.EditorAssetLibrary.duplicate_asset(src_map, dst_map):
            unreal.EditorAssetLibrary.save_asset(dst_map, only_if_is_dirty=False)
            log("duplicated and saved official base %s -> %s" % (src_map, dst_map))
            return True
    except Exception:
        log("EAL duplicate failed, fallback to disk copy")
        traceback.print_exc()
    import shutil
    src_f = _disk_umap(src_map)
    dst_f = _disk_umap(dst_map)
    try:
        os.makedirs(os.path.dirname(dst_f), exist_ok=True)
        shutil.copy2(src_f, dst_f)
    except Exception as e:
        log("FAIL disk copy %s -> %s: %r" % (src_f, dst_f, e))
        traceback.print_exc()
        return False
    unreal.AssetRegistryHelpers.get_asset_registry().scan_paths_synchronous(
        [MV_ROOT + "/Maps"], force_rescan=True)
    unreal.EditorAssetLibrary.save_asset(dst_map, only_if_is_dirty=False)
    ok = unreal.EditorAssetLibrary.does_asset_exist(dst_map)
    log("disk copy %s -> %s result: %s" % (src_f, dst_f, ok))
    return ok


@step("load MV_Stage")
def _load_stage(cfg):
    load_level(cfg.get("STAGE_MAP") or scene("stage"))

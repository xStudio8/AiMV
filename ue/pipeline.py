# -*- coding: utf-8 -*-
"""MV 的 UE 唯一生产入口：只消费 handoff v1，无 auto/mmd/ue 静默回退。

模块功能：manifest → 校验 → 导入 → 配置驱动装配 → mv-report/v1。
UE 侧不启动 Blender，只读 Blender 落盘的交接包与 doctor 报告。
"""
import json
import os
import sys

_SETUP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SETUP not in sys.path:
    sys.path.insert(0, _SETUP)
_PIPELINES = os.path.join(_SETUP, "pipelines")
if _PIPELINES not in sys.path:
    sys.path.insert(0, _PIPELINES)

import unreal

from contract.handoff import load_manifest
from contract.paths import (
    PROJECT, configured_stage_map, scene, stage_base,
)
from contract.sections import load as load_sections, validate as validate_sections
from ue import preflight, report as mv_report
from ue.import_handoff import import_handoff
from ue.log import report_path
from ue.stages.registry import build_assembly_plan, load_song_config

OUTFIT_MAP = os.path.join(_SETUP, "contract", "outfit_map.json")
EXPECTED_HANDOFF = "handoff_manifest.json"


def _arg_value(args, flag):
    if flag in args:
        i = args.index(flag)
        return args[i + 1] if i + 1 < len(args) else None
    prefix = flag + "="
    for arg in args:
        if arg.startswith(prefix):
            return arg[len(prefix):]
    return None


def run_legacy(*args, **kwargs):
    """兼容符号：只给出迁移提示，绝不执行旧 auto/mmd/ue 派发。"""
    raise SystemExit(
        "legacy auto/mmd/ue 调度已废弃；请改用 "
        "Scripts/MV/ue/pipeline.py --manifest <handoff_manifest.json> "
        "或设置 MV_HANDOFF（制作端导出器生成 %s）" % EXPECTED_HANDOFF)


def _outfit(song):
    with open(OUTFIT_MAP, encoding="utf-8") as f:
        return json.load(f).get(song) or {}


def load_stage_for_bindings(cfg):
    """在抓取 Actor 前加载配置指定的舞台；加载失败必须显性失败。"""
    stage_map = cfg.get("STAGE_MAP")
    if not stage_map:
        raise RuntimeError("cfg 缺 STAGE_MAP，无法加载官方模板派生舞台")
    exists = unreal.EditorAssetLibrary.does_asset_exist(stage_map)
    if not exists:
        raise RuntimeError("舞台关卡不存在: %s（请先从官方模板生成）" % stage_map)
    try:
        subsystem = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
        ok = bool(subsystem.load_level(stage_map))
    except Exception:
        ok = bool(unreal.EditorLevelLibrary.load_level(stage_map))
    if not ok:
        raise RuntimeError("舞台关卡加载失败: %s" % stage_map)
    return stage_map


def build_cfg(handoff, sections, imported, song_id=None):
    """把 handoff + sections + 导入结果拼成装配管线认的 cfg。"""
    anims = imported.get("anims") or {}
    dance = anims.get("dance") or next(iter(anims.values()), "")
    if not dance:
        raise RuntimeError("handoff 没有可用动作: %s" % handoff.mesh_fbx)
    song_key = song_id or sections["song"]
    outfit = _outfit(sections["song"])
    configured_stage = configured_stage_map(song_key)
    return {
        "MV_NAME": sections["song"],
        "MASTER_SEQ": None,
        "CREATE_MASTER": True,
        "CHAR_MESH": handoff.mesh_asset,
        "ABP_POST": None,
        "DANCE_ANIM": dance,
        "EXPR_ANIM": anims.get("expression"),
        "CAM_SEQ": None,
        "MUSIC": sections["audio"],
        "SPAWN_LOC": (0.0, 0.0, 0.0),
        "SPAWN_YAW": 0.0,
        "ACTOR_LABEL": outfit.get("actor_label") or handoff.mesh_asset.rsplit("/", 1)[-1],
        "STAGE_MAP": configured_stage or outfit.get("stage_map") or scene("stage"),
        "STAGE_BASE": stage_base(song_key),
        "FPS": int(sections["fps"]),
    }


def _resolve_sections(song_id, sections_path):
    if sections_path:
        return load_sections(sections_path)
    candidate = os.path.join(_SETUP, "config", song_id or "", "sections.json")
    if song_id and os.path.isfile(candidate):
        return load_sections(candidate)
    return load_sections(os.path.join(
        _SETUP, "workflow", "s01_preprod", "examples", "sections.json"))


def run_handoff(manifest_path, song_id=None, sections_path=None,
                skip_preflight=False, mode="assemble"):
    """新流程：只吃 manifest + 唯一配置源，不猜资产路径。"""
    if mode != "assemble":
        raise SystemExit("不支持的 --mode=%r（本入口只做 assemble）" % mode)
    handoff = load_manifest(manifest_path)
    preflight.check_handoff(handoff)
    preflight.check_cache(PROJECT, skip=skip_preflight, caller="ue.pipeline")
    imported = import_handoff(handoff)

    sections = _resolve_sections(song_id, sections_path)
    errs = validate_sections(sections)
    if errs:
        raise RuntimeError("sections.json: %s" % "; ".join(errs))
    song_id = song_id or sections.get("song") or "mv"
    config = load_song_config(song_id)

    plan = build_assembly_plan(song_id, handoff, sections=sections, config=config)
    cfg = build_cfg(handoff, sections, imported, song_id=song_id)
    loaded_stage = load_stage_for_bindings(cfg)
    cfg["MASTER_SEQ"] = plan["master_sequences"][0]
    cfg["FPS"] = plan["fps"]
    cfg["CAMERA_CUTS"] = plan["camera_cuts"]
    cfg["BINDINGS"] = plan["bindings"]
    cfg["MUSIC"] = plan["music_track"] or cfg["MUSIC"]

    # 旧装配器负责创建 Master 并写动画/音乐；spawnable 计划必须在序列已存在后执行。
    from mv_pipeline_mmd import run as assemble
    ok = bool(assemble(cfg))
    from ue.stages.assemble import execute_plan
    if ok:
        execution = execute_plan(plan, cfg)
        # execute_plan 只改内存序列；必须显式落盘，否则报告 PASS 而资产仍是旧状态。
        unreal.EditorAssetLibrary.save_asset(cfg["MASTER_SEQ"], only_if_is_dirty=False)
    else:
        execution = {"bindings": 0, "camera_cuts": 0}
    out = report_path("MVPipe_assemble.json", stage="")
    mv_report.emit_step_results(
        out,
        [
            {"name": "handoff", "status": "PASS", "detail": manifest_path},
            {"name": "import", "status": "PASS", "detail": cfg["CHAR_MESH"]},
            {"name": "stage", "status": "PASS",
             "detail": "%s <- %s" % (loaded_stage, cfg["STAGE_BASE"])},
            {"name": "bindings", "status": "PASS",
             "detail": "%d bindings / %d cuts"
             % (execution["bindings"], execution["camera_cuts"])},
            {"name": "assemble", "status": "PASS" if ok else "FAIL",
             "detail": cfg["MASTER_SEQ"]},
        ],
        generator="ue.pipeline",
        run_complete=ok,
        sources=[manifest_path, out],
    )
    unreal.log("[MVPipe] report -> %s" % out)
    return ok


def main(argv=None, pipeline="auto", config_mmd=None, config_ue=None):
    args = list(argv or ())
    manifest = _arg_value(args, "--manifest") or os.environ.get("MV_HANDOFF")
    song_id = _arg_value(args, "--song-id") or os.environ.get("MV_SONG_ID")
    mode = _arg_value(args, "--mode") or os.environ.get("MV_MODE") or "assemble"
    sections_path = _arg_value(args, "--sections") or os.environ.get("MV_SECTIONS")
    if not manifest:
        raise SystemExit(
            "缺少 handoff manifest：请传 --manifest 或设置 MV_HANDOFF；"
            "期望路径 <导出目录>/%s（由 Blender 导出器生成）" % EXPECTED_HANDOFF)
    kwargs = {}
    if song_id:
        kwargs["song_id"] = song_id
    if sections_path:
        kwargs["sections_path"] = sections_path
    if "--skip-preflight" in args or os.environ.get("MV_SKIP_PREFLIGHT"):
        kwargs["skip_preflight"] = True
    if mode != "assemble":
        kwargs["mode"] = mode
    return 0 if run_handoff(manifest, **kwargs) else 1


if __name__ == "__main__":
    raise SystemExit(main())

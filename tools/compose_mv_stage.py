# -*- coding: utf-8 -*-
"""按歌曲风格动态组合库条目到 MV_Stage。

模块功能：读 `library_manifest.json` + `song_analysis.json`，统一调用
`mv_match` 的策略驱动打分/选择，在舞台锚点 spawn Niagara 并记录灯光/相机模板。
打分权重只来自 `contract.match_policy`，本文件不再保留本地分叉实现。
组合结果保存为薄壳关卡 `/Game/MV/Maps/<歌>/Compose_<歌>.umap`，报告仍落
`Saved/MV/Log/<日期>/s05_set/`。

用法（Scripts/MV 下，UE commandlet / 编辑器均可）:
  python tools/compose_mv_stage.py --song-analysis <song_analysis.json路径>
"""
import json
import os
import sys

import unreal

HERE = os.path.dirname(os.path.abspath(__file__))
MV = os.path.dirname(HERE)
if MV not in sys.path:
    sys.path.insert(0, MV)

import mv_log  # noqa: E402
import mv_match  # noqa: E402
from contract.match_policy import load_policy  # noqa: E402

MANIFEST = os.path.join(MV, "asset", "library_manifest.json")
STAGE_MAP = "/Game/MV/Maps/MV_Stage"
# 舞台特效锚点: 命中条目按序摆放在舞台两侧与顶部
FX_ANCHORS = [(-350, 0, 150), (350, 0, 150), (0, -400, 300)]


def load_manifest():
    return mv_match.load_manifest(MANIFEST)


def pick_category(category, manifest, analysis, policy=None):
    """唯一选择入口：调用 mv_match.pick_top，返回 [(entry, how, trace)]。"""
    resolved = policy or load_policy()
    entries = (manifest.get("categories") or {}).get(category) or []
    return mv_match.pick_top(entries, analysis, k=1, policy=resolved)


def main():
    args = sys.argv[1:]
    if "--song-analysis" in args:
        index = args.index("--song-analysis")
        if index + 1 >= len(args):
            print("[COMPOSE] 用法: --song-analysis <song_analysis.json>")
            return
        song_file = os.path.abspath(args[index + 1])
    else:
        print("[COMPOSE] 用法: --song-analysis <song_analysis.json>")
        return
    with open(song_file, encoding="utf-8") as f:
        analysis = json.load(f)
    song = (analysis.get("id") or "unknown").strip()
    manifest = load_manifest()
    policy = load_policy()

    # 载入统一舞台
    if not unreal.EditorLevelLibrary.load_level(STAGE_MAP):
        print("[COMPOSE] FAIL 舞台关卡加载失败: %s" % STAGE_MAP)
        return
    report = {"song": song, "policy_schema": policy["schema"], "picked": {}}

    # fx: 在舞台锚点 spawn Niagara（fx1/fx2 取不同条目，不重复）
    fx_picks = mv_match.pick_top(
        (manifest.get("categories") or {}).get("fx", []), analysis, k=2, policy=policy)
    for index, (entry, how, trace) in enumerate(fx_picks, 1):
        fx_name = "fx%d" % index
        report["picked"][fx_name] = {"name": entry["name"], "how": how,
                                     "trace": trace}
        asset = unreal.load_asset(entry["asset"])
        if not asset:
            report["picked"][fx_name]["error"] = "资产加载失败: %s" % entry["asset"]
            continue
        anchor = FX_ANCHORS[min(index - 1, len(FX_ANCHORS) - 1)]
        loc = unreal.Vector(*anchor)
        rot = unreal.Rotator(0, 0, 0)
        unreal.EditorLevelLibrary.spawn_actor_from_object(asset, loc, rot)
    if not fx_picks:
        report["fx_fallback"] = "no-entry"

    # lighting: 记录命中的灯光方案（子关卡加载留接口）
    picks = pick_category("lighting", manifest, analysis, policy)
    if picks:
        entry, how, trace = picks[0]
        report["picked"]["lighting"] = {"name": entry["name"], "how": how,
                                        "trace": trace,
                                        "level": entry.get("level")}

    # cameras: 记录命中模板
    picks = pick_category("cameras", manifest, analysis, policy)
    if picks:
        entry, how, trace = picks[0]
        report["picked"]["cameras"] = {"name": entry["name"], "how": how,
                                       "trace": trace}

    # 薄壳组装关卡: 另存为 /Game/MV/Maps/<歌>/Compose_<歌>.umap
    out_dir = "/Game/MV/Maps/%s" % song
    out_path = "%s/Compose_%s" % (out_dir, song)
    saver = unreal.EditorLoadingAndSavingUtils
    if hasattr(saver, "save_map_world"):
        saver.save_map_world(unreal.EditorLevelLibrary.get_editor_world(), out_path)
    else:
        saver.save_map(unreal.EditorLevelLibrary.get_editor_world(), out_path)
    report["assembled_level"] = out_path

    log_dir = mv_log.log_dir(stage="s05_set")
    rep_file = os.path.join(log_dir, "compose_%s_report.json" % song)
    with open(rep_file, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    print("[COMPOSE] report -> %s" % rep_file)
    print("[COMPOSE] level -> %s" % out_path)


if __name__ == "__main__":
    main()

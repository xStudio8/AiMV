# -*- coding: utf-8 -*-
"""workflow/drama/front_chain.py — 017-A 前端创作链影子运行 CLI（S01-S04）。

阶段（纯 Python 确定性实现，LLM 草稿可后接；不 import unreal）：
  rights  S01 版权准入：登记来源 hash/授权范围 → rights.json（blocked 即终止）
  bible   S02 故事圣经：实体/弧光/不变量 → story_bible.json（人工签核后只读）
  script  S03 剧本结构化：场次/对白 → script.json（Fountain 人读稿另存）
  shots   S04 分镜编译：场次 → episode.schema shots → episode_front.json
  parse   S01-S04 解析层：六格式 → 校验 → 源件归档 → episode_front + 指纹 + manifest

产物落 runs/<run_id>/，全部过 contract/drama_front.py 校验后才写盘。
用法：
  python workflow/drama/front_chain.py all --parse-dir <六格式目录> --run-id demo01
  python workflow/drama/front_chain.py parse --parse-dir <六格式目录> --run-id demo01
  python workflow/drama/front_chain.py all --in novel.txt --run-id demo01
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_MV = os.path.dirname(os.path.dirname(_HERE))
if _MV not in sys.path:
    sys.path.insert(0, _MV)

from contract import drama_front  # noqa: E402
from contract import run_manifest  # noqa: E402
from contract.episode_checks import validate_episode as _validate_episode  # noqa: E402


def drama_front_validate(ep):
    """episode.schema 口径校验（复用 episode_checks 唯一事实源）。"""
    return _validate_episode(ep)


def _runs_dir(run_id):
    root = os.path.join(_MV, "pipelines", "runs", run_id)
    os.makedirs(root, exist_ok=True)
    return root


def _write_json(path, obj):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    return path


# 解析层六格式；归档到 run 目录时使用稳定文件名（输入可带 .example 后缀）。
_PARSE_SOURCES = {
    "outline": "outline.json",
    "characters": "characters.json",
    "art_style": "art_style.json",
    "script_raw": "script_raw.json",
    "script_normalized": "script_normalized.json",
    "storyboard": "storyboard.json",
}


def _write_episode_front(run_dir, episode):
    """唯一 episode_front 写入口：JSON + 指纹同步，避免两轨指纹失配。"""
    path = _write_json(os.path.join(run_dir, "episode_front.json"), episode)
    fp = drama_front.normalize_fingerprint(episode)
    _write_json(os.path.join(run_dir, "episode_front.fingerprint"),
                {"sha256": fp})
    return path


def _assert_track(run_dir, track):
    """同一 run 只允许一条轨道；返回 manifest 行，防止 episode_front 互相覆盖。"""
    rows = run_manifest.load_manifest(run_dir)
    stages = {row.get("stage") for row in rows}
    if track == "parse" and stages - {"parse"}:
        raise ValueError("run 已存在旧轨阶段 %s，禁止混入 parse 新轨；请换 --run-id"
                         % ", ".join(sorted(stages - {"parse"})))
    if track == "legacy" and "parse" in stages:
        raise ValueError("run 已存在 parse 新轨，禁止混入旧轨；请换 --run-id")
    return rows


def _archive_parse_sources(run_dir, sources):
    """把六格式源件复制到 run 目录，保留稳定文件名供复现/审计。"""
    archived = []
    for name, filename in _PARSE_SOURCES.items():
        src = sources[name]
        dst = os.path.join(run_dir, filename)
        if os.path.abspath(src) != os.path.abspath(dst):
            shutil.copyfile(src, dst)
        archived.append(filename)
    return archived


def stage_rights(novel_path, run_dir, source_name=None, scope=None, status="cleared"):
    """S01 版权准入：来源登记 + 授权范围结构化。"""
    rights = {
        "source_name": source_name or os.path.basename(novel_path),
        "source_hash": drama_front.sha256_of(novel_path),
        "source_path": os.path.abspath(novel_path),
        "scope": dict({"adapt": True, "derivative": False, "commercial": True,
                       "term": "", "region": "CN"}, **(scope or {})),
        "voice_clone": False,
        "status": status,
        "remediation": "conditional：需补充授权条款（改编/衍生/商用范围书面确认）"
                       if status == "conditional" else "",
    }
    errors, warnings = drama_front.validate_rights(rights)
    if errors:
        raise ValueError("S01 rights 校验失败: %s" % "; ".join(errors))
    path = _write_json(os.path.join(run_dir, "rights.json"), rights)
    return path, rights, warnings


def stage_bible(run_dir, title, characters, invariants, style_card=None):
    """S02 故事圣经：人物弧光/世界观不变量（签核后只读）。"""
    bible = {
        "title": title,
        "characters": characters,
        "invariants": invariants,
        "style_card": style_card or {"color": "冷色低饱和", "camera": "中近景为主"},
    }
    errors, warnings = drama_front.validate_bible(bible)
    if errors:
        raise ValueError("S02 bible 校验失败: %s" % "; ".join(errors))
    path = _write_json(os.path.join(run_dir, "story_bible.json"), bible)
    return path, bible, warnings


def stage_script(run_dir, title, scenes, bible=None, target_duration_seconds=None):
    """S03 剧本结构化：场次卡/对白/动作行 + Fountain 人读稿。"""
    script = {
        "title": title,
        "scenes": scenes,
        "target_duration_seconds": target_duration_seconds,
    }
    errors, warnings = drama_front.validate_script(script, bible=bible)
    if errors:
        raise ValueError("S03 script 校验失败: %s" % "; ".join(errors))
    path = _write_json(os.path.join(run_dir, "script.json"), script)
    fountain_path = _write_fountain(os.path.join(run_dir, "script.fountain"), script)
    return path, script, warnings, fountain_path


def _write_fountain(path, script):
    lines = ["Title: %s" % script.get("title", ""), ""]
    for sc in script["scenes"]:
        lines.append("%s" % sc.get("slug", "INT. 场景"))
        if sc.get("goal") and sc.get("conflict") and sc.get("turn"):
            lines.append("〔目标〕%s 〔冲突〕%s 〔转折〕%s"
                         % (sc["goal"], sc["conflict"], sc["turn"]))
        for d in sc.get("dialogues") or []:
            lines.append("")
            lines.append(str(d["speaker_id"]).upper())
            lines.append(d.get("text", ""))
        for a in sc.get("action_lines") or []:
            lines.append("")
            lines.append(str(a))
        lines.append("")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    return path


def stage_shots(run_dir, script, default_map=None, fps=30):
    """S04 分镜编译：场次 → episode.schema shots（确定性编译）+ 指纹。"""
    _assert_track(run_dir, "legacy")
    ep, errors = drama_front.compile_shots(
        script, default_map=default_map, fps=fps)
    if errors:
        raise ValueError("S04 shots 编译失败: %s" % "; ".join(errors))
    verr, _vw = drama_front_validate(ep)
    if verr:
        raise ValueError("S04 episode.schema 形状校验失败: %s" % "; ".join(verr))
    path = _write_episode_front(run_dir, ep)
    return path, ep, []


def run_chain(novel_path, run_dir, title, characters, invariants,
              scenes, default_map=None, fps=30, rights_status="cleared",
              target_duration_seconds=None, catalog_path=None):
    """影子运行全链：S01→S12，任一环节校验失败即终止（宪法 V）。

    每阶段产物经 contract/run_manifest.emit 写入指纹链
    （parent_hash 贯穿，replay 可校验链完整性与产物一致性）。
    """
    os.makedirs(run_dir, exist_ok=True)
    _rows = _assert_track(run_dir, "legacy")
    parent = _rows[-1] if _rows else None

    rights_path, _rights, _w = stage_rights(
        novel_path, run_dir, status=rights_status)
    parent = run_manifest.emit("rights", _rights, run_dir, parent=parent)

    bible_path, _bible, _w2 = stage_bible(
        run_dir, title, characters, invariants)
    parent = run_manifest.emit("bible", _bible, run_dir, parent=parent)

    script_path, _script, _w3, _f = stage_script(
        run_dir, title, scenes, bible=_bible,
        target_duration_seconds=target_duration_seconds)
    parent = run_manifest.emit("script", _script, run_dir, parent=parent)

    shots_path, ep, _e = stage_shots(run_dir, _script, default_map=default_map,
                                     fps=fps)
    parent = run_manifest.emit("shots", ep, run_dir, parent=parent)

    match_path, plan, gap = stage_match(run_dir, ep, script=_script,
                                        catalog_path=catalog_path)
    parent = run_manifest.emit("match", {"plan": plan, "gap": gap}, run_dir,
                               parent=parent)

    deliver_dir, derrors, dpayload = stage_deliver(
        run_dir, ep, script=_script, catalog_path=catalog_path,
        mp4_path=_find_mp4(ep["episode_id"]))
    parent = run_manifest.emit("deliver", dpayload, run_dir, parent=parent)
    return {
        "rights": rights_path, "bible": bible_path, "script": script_path,
        "episode": shots_path, "episode_id": ep["episode_id"],
        "fingerprint": drama_front.normalize_fingerprint(ep),
        "match": match_path, "gap": gap,
        "deliver": deliver_dir, "deliver_errors": derrors,
    }


def stage_match(run_dir, ep, script=None, catalog_path=None):
    """S05 资产需求匹配：episode 镜头/角色 → demand → 混合检索 → 缺口清单。"""
    from contract.asset_catalog import (
        add_demand, demands_from_episode, load_store, match_demands,
        save_store)
    store = load_store(catalog_path) if catalog_path and \
        os.path.isfile(catalog_path) else {"asset": {}, "tag": {}, "demand": {},
                                           "lineage": []}
    fresh = demands_from_episode(ep, script)
    for d in fresh:
        add_demand(store, d)
    plan, gap = match_demands(store, demands=fresh)
    if catalog_path and os.path.isfile(catalog_path):
        save_store(catalog_path, store)  # demand 表回写（幂等：同 id 覆盖）
    path = _write_json(os.path.join(run_dir, "asset_plan.json"),
                       {"plan": plan, "gap": gap})
    return path, plan, gap


def stage_deliver(run_dir, ep, script=None, catalog_path=None,
                  mp4_path=None, ffmpeg=None):
    """S12 交付合规：license_manifest + ai_disclosure 落盘 + 响度验收。

    - license_manifest：条目来自资产目录台账（contract/asset_catalog）
    - ai_disclosure：对白均来自 TTS（voice）时全量声明
    - 响度：mp4 有音频轨时用 ffmpeg loudnorm 测量（缺失 → WARN 跳过）
    返回 (deliver_dir, errors)：errors 非空即交付门禁未过。
    """
    from contract import delivery
    from contract.asset_catalog import load_store
    catalog = load_store(catalog_path) if catalog_path and \
        os.path.isfile(catalog_path) else {"asset": {}}
    manifest, merrors = delivery.build_license_manifest(
        catalog["asset"].values())
    ai_segments = [
        {"segment": d["demand_id"], "kind": "voice",
         "note": "TTS 对白轨（audio-first）"}
        for d in catalog["demand"].values()]
    disclosure, derrors = delivery.build_ai_disclosure(
        ep.get("episode_id"), ai_segments, tts_model="TTS（017-D 接入）")
    errors = merrors + derrors
    if mp4_path and os.path.isfile(mp4_path) and ffmpeg and \
            os.path.isfile(ffmpeg):
        measured_i, measured_peak = _measure_loudness(ffmpeg, mp4_path)
        errors += delivery.validate_loudness(measured_i, measured_peak)
    else:
        print("[front_chain] WARN 响度未测：mp4 或 ffmpeg 不可用")
    deliver_dir = os.path.join(run_dir, "deliver")
    os.makedirs(deliver_dir, exist_ok=True)
    delivery.save_delivery(deliver_dir, manifest, disclosure)
    payload = {"manifest": manifest, "disclosure": disclosure}
    if errors:
        print("[front_chain] 交付门禁 FAIL: %s" % "; ".join(errors))
    return deliver_dir, errors, payload


def _measure_loudness(ffmpeg, media):
    """ffmpeg loudnorm 测量（单遍 print_format=json）；失败返回 (None, None)。"""
    import re
    import subprocess
    proc = subprocess.run(
        [ffmpeg, "-i", media, "-af", "loudnorm=print_format=json",
         "-f", "null", "-"], capture_output=True, text=True, errors="replace")
    match = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", proc.stderr or "")
    if not match:
        return None, None
    try:
        m = json.loads(match.group(0))
        return float(m.get("input_i")), float(m.get("input_tp", -1))
    except (ValueError, TypeError):
        return None, None


def _find_mp4(episode_id):
    """渲染产物 mp4（016 执行器输出位）；不存在返回 None（响度 WARN 跳过）。"""
    path = os.path.join(_MV, "Saved", "MovieRenders", episode_id,
                        "%s.mp4" % episode_id)
    return path if os.path.isfile(path) else None


def stage_parse(parse_dir, run_dir, fps=30, default_map=None):
    """解析层入口：读六个新格式 JSON → 校验 → 交叉对账 → 归一到 IR。

    输入目录需含 outline/characters/art_style/script_raw/
    script_normalized/storyboard 六个 .json（见 parse_contract/）。
    任何校验失败即抛 ValueError（宪法 V：拦在生成前）。
    返回 (episode_path, episode, report)：report 记录各格式校验结果与告警。
    """
    from workflow.drama import shuohao_adapter as sa

    sources = {}

    def _load(name):
        # 优先正式产物 name.json，回退示例 name.example.json（便于直接验证示例）
        candidates = [os.path.join(parse_dir, name + ".json"),
                      os.path.join(parse_dir, name + ".example.json")]
        path = next((p for p in candidates if os.path.isfile(p)), None)
        if not path:
            raise ValueError("解析层缺产物: %s（或 %s）" % tuple(candidates))
        sources[name] = path
        with open(path, encoding="utf-8") as f:
            return json.load(f)

    outline = _load("outline")
    characters = _load("characters")
    art = _load("art_style")
    script_raw = _load("script_raw")
    script_norm = _load("script_normalized")
    storyboard = _load("storyboard")

    report = {"parse_dir": os.path.abspath(parse_dir), "checks": {}, "warnings": []}
    all_errors = []

    def _check(name, fn, obj):
        errors, warnings = fn(obj)
        report["checks"][name] = {"errors": errors, "warnings": warnings}
        all_errors.extend("%s: %s" % (name, e) for e in errors)
        report["warnings"].extend("%s: %s" % (name, w) for w in warnings)

    _check("outline", drama_front.validate_outline, outline)
    _check("characters", drama_front.validate_characters, characters)
    _check("art_style", drama_front.validate_art_style, art)
    _check("storyboard", drama_front.validate_storyboard, storyboard)

    # script 两视图：raw 走结构检查，normalized 走唯一事实源校验
    if script_raw.get("stage") != "raw":
        all_errors.append("script_raw.stage 须为 raw")
    if script_norm.get("stage") != "normalized":
        all_errors.append("script_normalized.stage 须为 normalized")
    adapted = sa.adapt_script(script_raw)
    if adapted.get("scenes") != script_norm.get("scenes"):
        all_errors.append("script_raw 归一结果与 script_normalized 不一致（两视图须同步）")
    s_err, s_warn = drama_front.validate_script(
        script_norm, bible=drama_front.bible_from_parts(characters, art))
    report["checks"]["script"] = {"errors": s_err, "warnings": s_warn}
    all_errors.extend("script: %s" % e for e in s_err)
    report["warnings"].extend("script: %s" % w for w in s_warn)

    x_err, x_warn = drama_front.cross_validate_parsed(
        outline, characters, art, script_raw, storyboard)
    report["checks"]["cross_refs"] = {"errors": x_err, "warnings": x_warn}
    all_errors.extend("cross_refs: %s" % e for e in x_err)
    report["warnings"].extend("cross_refs: %s" % w for w in x_warn)

    if all_errors:
        raise ValueError("解析层校验失败:\n  " + "\n  ".join(all_errors))

    # 归一到 IR：复用适配器唯一事实源
    episode, msgs = sa.build_episode(
        storyboard, script_json=script_raw, default_map=default_map, fps=fps)
    verr, vwarn = drama_front_validate(episode)
    if verr or msgs:
        raise ValueError("解析层→IR 归一失败: %s" % (verr + msgs))
    report["warnings"].extend("ir: %s" % w for w in vwarn)

    rows = _assert_track(run_dir, "parse")
    os.makedirs(run_dir, exist_ok=True)
    report["archived"] = _archive_parse_sources(run_dir, sources)
    ep_path = _write_episode_front(run_dir, episode)
    row = run_manifest.emit("parse", episode, run_dir,
                            parent=rows[-1] if rows else None)
    report["manifest"] = {"stage": row["stage"], "hash": row["hash"],
                          "hash8": row["hash8"], "ir_path": row["ir_path"]}
    _write_json(os.path.join(run_dir, "parse_report.json"), report)
    return ep_path, episode, report


def main(argv=None):
    parser = argparse.ArgumentParser(description="017-A/B 前端创作链影子运行")
    parser.add_argument("stage", choices=["parse", "rights", "bible", "script",
                                          "shots", "match", "all"])
    parser.add_argument("--in", dest="novel", help="小说/片段文本路径（S01 来源登记用）")
    parser.add_argument("--parse-dir", dest="parse_dir", default=None,
                        help="parse 阶段：六个解析层 JSON 所在目录（parse_contract/examples）")
    parser.add_argument("--map", dest="default_map", default=None,
                        help="parse 阶段：IR 渲染关卡 /Game 路径")
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--run-id", default="run_demo")
    parser.add_argument("--title", default="未命名短剧")
    parser.add_argument("--catalog", dest="catalog", default=None,
                        help="资产目录 JSON（S05 匹配用）")
    ns = parser.parse_args(argv)
    if ns.stage == "rights" and not ns.novel:
        parser.error("rights 阶段需要 --in <小说文本>")
    if ns.stage == "all" and not (ns.novel or ns.parse_dir):
        parser.error("all 阶段需要 --parse-dir <解析层 JSON 目录>（新轨）"
                     "或 --in <小说文本>（旧轨）")
    if ns.stage == "parse" and not ns.parse_dir:
        parser.error("parse 阶段需要 --parse-dir <解析层 JSON 目录>")
    run_dir = _runs_dir(ns.run_id)
    print("[front_chain] 阶段=%s run=%s" % (ns.stage, ns.run_id))
    print("[front_chain] run 目录: %s" % run_dir)

    if ns.stage == "parse" or (ns.stage == "all" and ns.parse_dir):
        if ns.stage == "all":
            print("[front_chain] 路由: 新轨 parse（--parse-dir）")
        try:
            ep_path, ep, report = stage_parse(
                ns.parse_dir, run_dir, fps=ns.fps, default_map=ns.default_map)
        except ValueError as exc:
            print("[front_chain] parse 校验失败:\n%s" % exc, file=sys.stderr)
            return 1
        warns = report.get("warnings") or []
        print("[front_chain] parse OK: episode_id=%s shots=%d warnings=%d"
              % (ep["episode_id"], len(ep["shots"]), len(warns)))
        for w in warns:
            print("  WARN %s" % w)
        print("[front_chain] 产物: %s" % ep_path)
        return 0

    print("[front_chain] 影子运行：四阶段需结构化输入（characters/invariants/scenes），"
          "LLM 草稿经 contract/drama_front 校验后接入（017-A 后续批次）")
    return 0


if __name__ == "__main__":
    sys.exit(main())

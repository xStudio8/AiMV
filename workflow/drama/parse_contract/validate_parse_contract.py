# -*- coding: utf-8 -*-
"""workflow/drama/parse_contract/validate_parse_contract.py — 解析层 JSON 格式自测。

纯标准库、无 jsonschema 依赖。校验五类产物的必需字段/枚举/ID 交叉引用，
并用仓库唯一事实源（contract.drama_front + shuohao_adapter + validate_episode）
验证归一链能走到 episode.schema。

用法（仓库根 Scripts/MV 下运行）：
  python workflow/drama/parse_contract/validate_parse_contract.py --examples workflow/drama/parse_contract/examples
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
# parse_contract → drama → workflow → MV
_MV = os.path.dirname(os.path.dirname(os.path.dirname(_HERE)))
if _MV not in sys.path:
    sys.path.insert(0, _MV)

ID_RE = re.compile(r"^[A-Za-z0-9_\-]+$")


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def need(cond, msg, errors):
    if not cond:
        errors.append(msg)


def check_outline(o, errors):
    for k in ("schema_version", "source", "title", "premise", "main_line",
              "characters_plan", "episodes", "reusable_sets"):
        need(k in o, "outline 缺字段: %s" % k, errors)
    need(bool(o.get("episodes")), "outline.episodes 须非空", errors)
    need(all(ID_RE.match(c["char_id"]) for c in o.get("characters_plan", [])),
         "outline.characters_plan.char_id 非法", errors)
    need(all(ID_RE.match(s["set_id"]) for s in o.get("reusable_sets", [])),
         "outline.reusable_sets.set_id 非法", errors)


def check_characters(c, errors):
    need(all(k in c for k in ("schema_version", "title", "characters", "relationships")),
         "characters 缺顶层字段", errors)
    ids = set()
    for ch in c.get("characters", []):
        cid = ch.get("character_id", "")
        need(bool(ID_RE.match(cid)), "character_id 非法: %r" % cid, errors)
        need(cid not in ids, "character_id 重复: %s" % cid, errors)
        ids.add(cid)
        arc = ch.get("arc") or {}
        for st in ("desire", "obstacle", "price"):
            need(bool(arc.get(st)), "%s 弧光缺 %s" % (cid, st), errors)
        need(bool(ch.get("consistency_anchors")), "%s 缺一致性锚点" % cid, errors)
    return ids


def check_art(a, errors):
    for k in ("schema_version", "title", "style_card", "scenes", "props", "invariants"):
        need(k in a, "art_style 缺字段: %s" % k, errors)
    need(bool(a.get("style_card", {}).get("palette")), "style_card.palette 空", errors)
    need(len(a.get("invariants", [])) >= 5, "invariants 须 ≥5", errors)
    ids = set()
    for s in a.get("scenes", []):
        sid = s.get("set_id", "")
        need(bool(ID_RE.match(sid)), "set_id 非法: %r" % sid, errors)
        need(sid not in ids, "set_id 重复: %s" % sid, errors)
        ids.add(sid)
        need(bool(s.get("anchors")), "%s 缺场景锚点" % sid, errors)
    return ids


def check_script_raw(s, errors):
    need(s.get("stage") == "raw", "script_raw.stage 须 raw", errors)
    need(bool(s.get("episodes")), "script_raw.episodes 空", errors)
    for ep in s.get("episodes", []):
        for sc in ep.get("scenes", []):
            need(bool(sc.get("sceneId")), "scene 缺 sceneId", errors)
            need(bool(sc.get("flow")), "scene %s flow 空" % sc.get("sceneId"), errors)
            for b in sc.get("flow", []):
                has_action = bool(b.get("action"))
                has_line = bool(b.get("speaker")) and bool(b.get("line"))
                need(has_action or has_line, "flow 节拍须 action 或 speaker+line", errors)


def check_storyboard(sb, errors):
    need(all(k in sb for k in ("schema_version", "source", "episodes")),
         "storyboard 缺顶层字段", errors)
    for ep in sb.get("episodes", []):
        for seg in ep.get("segments", []):
            need(bool(seg.get("id")), "segment 缺 id", errors)
            for cut in seg.get("cuts", []):
                need(float(cut.get("seconds", 0)) > 0, "cut.seconds 须 >0", errors)
                need(cut.get("size") in ("wide", "medium", "close", "extreme_close", "over_shoulder"),
                     "cut.size 非法: %r" % cut.get("size"), errors)


def check_cross_refs(outline, chars, art, script, storyboard, errors):
    """ID 引用对账：outline.characters_plan / characters / script / storyboard。"""
    char_ids = {c["character_id"] for c in chars.get("characters", [])}
    for cp in outline.get("characters_plan", []):
        need(cp["char_id"] in char_ids or cp["char_id"] == "VO" or cp["action"] == "drop",
             "outline 引用未定义角色: %s" % cp["char_id"], errors)
    ep = script.get("episodes", [{}])[0]
    for sc in ep.get("scenes", []):
        for who in sc.get("characters", []):
            need(who in char_ids or who == "VO",
                 "script 引用未定义角色: %s" % who, errors)
    set_ids = {s["set_id"] for s in art.get("scenes", [])}
    for rs in outline.get("reusable_sets", []):
        need(rs["set_id"] in set_ids, "outline 引用未定义场景: %s" % rs["set_id"], errors)
    for seg in ep_segments(storyboard):
        if seg.get("set"):
            need(seg["set"] in set_ids, "storyboard 引用未定义场景: %s" % seg["set"], errors)


def ep_segments(sb):
    for ep in sb.get("episodes", []):
        for seg in ep.get("segments", []):
            yield seg


def verify_pipeline(examples, errors):
    """用唯一事实源验证归一链能到 episode.schema。"""
    try:
        from workflow.drama import shuohao_adapter as sa
        from contract import drama_front as df
        from contract.episode_checks import validate_episode
    except Exception as e:
        errors.append("无法 import 归一链模块: %s" % e)
        return
    raw = load(os.path.join(examples, "script_raw.example.json"))
    norm = load(os.path.join(examples, "script_normalized.example.json"))
    chars = load(os.path.join(examples, "characters.example.json"))
    art = load(os.path.join(examples, "art_style.example.json"))
    sb = load(os.path.join(examples, "storyboard.example.json"))

    adapted = sa.adapt_script(raw)
    if adapted["scenes"] != norm["scenes"]:
        errors.append("adapt_script(raw) 与 script_normalized 不一致")
    verr, _ = df.validate_script(norm, bible={"characters": chars["characters"]})
    errors += ["validate_script: %s" % e for e in verr]
    bible = {"title": "t", "characters": chars["characters"],
             "invariants": art["invariants"], "style_card": art["style_card"]}
    berr, _ = df.validate_bible(bible)
    errors += ["validate_bible: %s" % e for e in berr]
    episode, msgs = sa.build_episode(sb, script_json=raw, fps=30)
    everr, _ = validate_episode(episode)
    errors += ["validate_episode: %s" % e for e in everr]
    errors += ["build_episode: %s" % m for m in msgs if m.lower().startswith("err")]


def main():
    ap = argparse.ArgumentParser(description="解析层 JSON 格式自测")
    ap.add_argument("--examples", required=True, help="示例目录")
    ap.add_argument("--skip-pipeline", action="store_true", help="跳过归一链验证")
    ns = ap.parse_args()

    errors = []
    o = load(os.path.join(ns.examples, "outline.example.json"))
    c = load(os.path.join(ns.examples, "characters.example.json"))
    a = load(os.path.join(ns.examples, "art_style.example.json"))
    sr = load(os.path.join(ns.examples, "script_raw.example.json"))
    sn = load(os.path.join(ns.examples, "script_normalized.example.json"))
    sb = load(os.path.join(ns.examples, "storyboard.example.json"))

    check_outline(o, errors)
    check_characters(c, errors)
    check_art(a, errors)
    check_script_raw(sr, errors)
    need(sn.get("stage") == "normalized", "script_normalized.stage 须 normalized", errors)
    check_storyboard(sb, errors)
    check_cross_refs(o, c, a, sr, sb, errors)
    if not ns.skip_pipeline:
        verify_pipeline(ns.examples, errors)

    if errors:
        print("FAIL (%d):" % len(errors))
        for e in errors:
            print("  -", e)
        return 1
    print("PASS — 解析层 6 个格式示例校验通过，归一链可到 episode.schema")
    return 0


if __name__ == "__main__":
    sys.exit(main())

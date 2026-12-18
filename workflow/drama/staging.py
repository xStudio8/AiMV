# -*- coding: utf-8 -*-
"""staging.py — AiMV drama 末段：每场开场站位（blocking）生成器。

补建说明：
  shuohao-skills 的 novel-staging 段在 AiMV 仓库中没有对应实现（SKILL 里
  的 novel-staging.mjs 属另一套 Node 管线，无法直接接入 AiMV 的 Python 管线）。
  本模块按 novel-staging SKILL 口径，用纯 Python 确定性产出每场「开场走位句」，
  供分镜第一段照抄；零依赖、零 API key。

输入：
  - episode(s)（episode.schema 形状，含 shots[].characters / camera.set）
  - 可选 script.json（scenes[].characters / flow，用于坐站与在场判定）
输出：
  staging = {source, episodes:[{ep, scenes:[{sceneId, blocking, readFrom, note}]}]}

走位句规则（确定性，不编造剧情）：
  - 出场人物取 shot.characters（无则回退 script.scenes.characters）。
  - 首镜景别判定坐/站：close/medium 视为“就坐或立于主位”，wide+ 视为“立于”。
  - 主位：第一个出镜角色 = 主位，居中面朝镜头；其余按序左右分列（同侧不叠人）。
  - 无人物：空镜占位句。
"""
from __future__ import annotations

import json
import os

# 景别 → 坐/站倾向（与 adapter._norm_size 口径一致）
_SIT = {"close": "就坐于主位", "medium close": "就坐", "medium": "立于主位",
        "wide": "立于", "full": "立于", "extreme wide": "立于",
        "over shoulder": "侧身立于", "extreme close": "俯身于"}


def _norm_size(size):
    if not size:
        return "medium"
    s = str(size).strip().lower()
    alias = {"近景": "close", "特写": "close", "中景": "medium", "全景": "wide",
             "远景": "wide", "大远景": "extreme wide", "中近景": "medium close",
             "过肩": "over shoulder", "全身": "full"}
    if s in _SIT:
        return s
    for cn, en in alias.items():
        if cn in str(size):
            return en
    return "medium"


def _blocking_for_scene(chars, size, setting, lighting=""):
    """按在场人物 + 首镜景别 + 场景，写一句开场走位。"""
    if not chars:
        loc = setting or "场景中央"
        return "%s空无一人，仅环境与道具入画（空镜）。" % (loc + "，" if loc else "")
    main = chars[0]
    rest = chars[1:]
    sit = _SIT.get(_norm_size(size), "立于")
    where = ("在%s" % setting) if setting else "在场中"
    parts = ["%s%s%s，面朝镜头" % (main, sit, where)]
    n = len(rest)
    for i, c in enumerate(rest):
        side = "左侧" if i % 2 == 0 else "右侧"
        # 同侧不叠人：同一侧多人时按第几位错开远近
        rank = i // 2 + 1
        depth = "近景" if rank == 1 else "远景"
        parts.append("%s于%s%s（%s）" % (c, side, "就坐" if _norm_size(size) in
                                        ("close", "medium close") else "站立", depth))
    sentence = "；".join(parts) + "。"
    if lighting:
        sentence += "光线基调：%s。" % lighting
    if n == 0:
        sentence += "无其他群演。"
    return sentence


def build_staging(episodes, script=None, source=""):
    """episode(s) → staging dict。

    episodes: episode dict 或 list[episode]。
    script: 可选 script.json（按 ep 对齐，补 characters/lighting）。
    """
    if isinstance(episodes, dict):
        episodes = [episodes]
    script_eps = {}
    if script:
        for se in script.get("episodes") or []:
            script_eps[se.get("ep")] = se

    out_eps = []
    for ei, ep in enumerate(episodes, start=1):
        shots = ep.get("shots") or []
        # 按 camera.set.asset 把 shots 粗分到“场”（同 asset 视为同场，保序）
        scenes = []
        seen = {}
        for sh in shots:
            asset = ((sh.get("set") or {}).get("asset")) or "场"
            if asset not in seen:
                seen[asset] = {"sceneId": "S%02d" % (len(scenes) + 1),
                               "chars": [], "size": "", "setting": asset,
                               "lighting": ""}
                scenes.append(seen[asset])
            rec = seen[asset]
            ch = sh.get("characters") or []
            if ch and not rec["chars"]:
                rec["chars"] = list(ch)
            if not rec["size"]:
                rec["size"] = sh.get("size") or (sh.get("camera") or {}).get("label", "")
        # 用 script 补 light/characters
        se = script_eps.get(ei) or (script.get("episodes")[ei - 1]
                                    if script and ei <= len(script.get("episodes") or []) else {})
        sc_objs = []
        for rec in scenes:
            chars = rec["chars"] or ([] if not se else None)
            # 回退：script 场景 characters（取首场景）
            if not chars and se:
                sc0 = (se.get("scenes") or [{}])[0]
                chars = list(sc0.get("characters") or [])
            blocking = _blocking_for_scene(chars, rec["size"], rec["setting"],
                                            rec.get("lighting", ""))
            sc_objs.append({
                "sceneId": rec["sceneId"],
                "setting": rec["setting"],
                "lighting": rec.get("lighting", ""),
                "characters": chars,
                "blocking": blocking,
                "readFrom": "episode.shots[].characters | script.scenes[].characters",
                "note": "AiMV workflow/drama/staging 生成（novel-staging SKILL 口径）",
            })
        out_eps.append({"ep": ei, "episode_id": ep.get("episode_id"),
                        "scenes": sc_objs})
    return {"source": source or "AiMV", "episodes": out_eps}


def write_staging(staging, path):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(staging, f, ensure_ascii=False, indent=2)
    return path


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="episode → 开场站位 staging.json")
    ap.add_argument("--episode", required=True, help="episode.json 或含 episodes 的数组")
    ap.add_argument("--script", default=None, help="可选 script.json")
    ap.add_argument("--out", default="staging.json")
    ns = ap.parse_args()
    ep = json.load(open(ns.episode, encoding="utf-8"))
    sc = json.load(open(ns.script, encoding="utf-8")) if ns.script else None
    st = build_staging(ep, sc, source=(sc or {}).get("source", ""))
    write_staging(st, ns.out)
    n = sum(len(e["scenes"]) for e in st["episodes"])
    print("[staging] episodes=%d scenes=%d -> %s" % (len(st["episodes"]), n, ns.out))

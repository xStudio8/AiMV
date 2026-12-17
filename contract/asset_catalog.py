# -*- coding: utf-8 -*-
"""contract/asset_catalog.py — 017-B 资产目录四表与混合检索（纯数据层）。

四表：asset（资产台账）/ tag（标签）/ demand（镜头需求）/ lineage（血缘）。
检索口径（课程方案第五章）：规则硬过滤（license/commercial_ok）在前，
标签打分软排序在后（复用 drama_asset_catalog.score），向量兜底可后接。
输出每个 demand 的 status：matched / generate / blocked + 缺口清单。
本模块是纯数据层：不 import unreal、不调 LLM；JSON 落盘，DuckDB 可作加速层。
"""
import json
import os

DEMAND_STATUS = ("matched", "reuse_with_edit", "generate", "blocked")


def empty_store():
    """空四表结构（asset/tag/demand/lineage）。"""
    return {"asset": {}, "tag": {}, "demand": {}, "lineage": []}


def load_store(path):
    """读目录存储；文件不存在返回空四表结构。"""
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    else:
        data = {}
    tables = data.get("tables", data)
    store = {"asset": {}, "tag": {}, "demand": {}, "lineage": []}
    for key in store:
        raw = tables.get(key) or []
        if key == "lineage":
            store[key] = list(raw)
        else:
            for row in raw:
                rid = row.get(key + "_id") or row.get("demand_id") or row.get("asset_id")
                if rid:
                    store[key][rid] = row
    return store


def save_store(path, store):
    body = {
        "asset": list(store["asset"].values()),
        "tag": list(store["tag"].values()),
        "demand": list(store["demand"].values()),
        "lineage": store["lineage"],
    }
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(body, f, ensure_ascii=False, indent=2)
    return path


def add_asset(store, asset):
    """登记资产台账；缺 license/commercial_ok 直接拒绝（入库即合规）。"""
    aid = asset.get("asset_id")
    if not aid:
        raise ValueError("asset 缺 asset_id: %r" % (asset,))
    if not asset.get("license"):
        raise ValueError("asset %s 缺 license 字段（入库即登记）" % aid)
    if not asset.get("commercial_ok"):
        raise ValueError("asset %s commercial_ok 必须显式为 true（默认拒绝）" % aid)
    store["asset"][aid] = dict(asset)
    for tag in asset.get("tags") or []:
        store["tag"]["%s::%s" % (aid, tag)] = {"asset_id": aid, "tag": tag}
    store["lineage"].append({"child": aid, "op": "ingest"})
    return aid


def add_demand(store, demand):
    """登记镜头需求；demand_id 由 shot_id+kind 派生（幂等：重复运行覆盖不累积）。"""
    did = demand.get("demand_id")
    if not did:
        did = "DM_%s_%s" % (demand.get("shot_id", "S000"),
                            demand.get("kind", "misc"))
    demand = dict(demand, demand_id=did)
    store["demand"][did] = demand
    return did


def match_demands(store, demands=None, min_score=1.0):
    """混合检索：规则硬过滤（合规）→ 标签打分软排序。

    demands：本轮要匹配的需求列表；缺省遍历目录内全部 demand（含历史档）。
    需求可带显式 tags（含中文同义标签，对应课程方案 tags.yaml 同义词机制）：
    候选分 = tag_score(asset, req) + 需求标签∩资产标签数。
    返回 (asset_plan, gap_list)：
      - status: matched（有合规候选）/ generate（库里没有，需制作）
      - matched 项 candidates 按分数降序，license 字段必非空
    """
    from contract.drama_asset_catalog import _tag_set, score as tag_score
    plan = []
    gap = []
    if demands is None:
        demands = list(store["demand"].values())
    for demand in demands:
        candidates = []
        blocked = demand.get("status") == "blocked"
        demand_tags = _tag_set(demand)
        # kind 已是硬过滤；req 不带 type——仅同类不算命中，分数只来自标签
        req = {"name": demand.get("text", "")}
        for asset in store["asset"].values():
            if blocked:
                continue
            if not (asset.get("commercial_ok") and asset.get("license")):
                continue
            if demand.get("kind") and asset.get("kind") != demand["kind"]:
                continue
            view = dict(asset, type=asset.get("kind", ""))
            s = tag_score(view, req)
            overlap = len(_tag_set(asset) & demand_tags)
            if overlap:
                s += overlap
            if s > 0:
                candidates.append({"asset_id": asset["asset_id"],
                                   "path": asset.get("path", ""),
                                   "license": asset.get("license", ""),
                                   "score": s})
        candidates.sort(key=lambda c: -c["score"])
        if blocked:
            status = "blocked"
        elif candidates:
            status = "matched"
        else:
            status = "generate"
        did = demand.get("demand_id")
        row = {"demand_id": did, "shot_id": demand.get("shot_id"),
               "text": demand.get("text", ""), "status": status,
               "kind": demand.get("kind", ""),
               "candidates": candidates[:5]}
        plan.append(row)
        if status != "matched":
            gap.append({"demand_id": did, "status": status,
                        "text": demand.get("text", "")})
    return plan, gap


def demands_from_episode(ep, script=None):
    """从 episode_front 提取需求：每镜环境（标签沿场景透传）+ 每角色网格。"""
    script_scenes = {}
    for sc in (script or {}).get("scenes") or []:
        script_scenes[sc.get("scene_id")] = sc
    demands = []
    for shot in ep.get("shots") or []:
        sc = script_scenes.get(shot.get("label", "").split(" ")[0], {})
        demands.append({"shot_id": shot.get("shot_id"),
                        "kind": "scene",
                        "text": shot.get("label", "") or shot.get("shot_id", ""),
                        "tags": sc.get("tags") or [],
                        "type": "scene"})
    for sc in (script or {}).get("scenes") or []:
        for a in sc.get("characters") or []:
            demands.append({"shot_id": sc.get("scene_id"),
                            "kind": "character",
                            "text": a, "type": "character"})
    return demands

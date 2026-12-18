#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
season_extend.py — 在 series 与 episode 之间插入 season 层，并把 sr001 续写成完整一季。

层级：workspace → series → season → episode → scene → shot
  - 单季短剧本可省略 season；本脚本演示"分多季"时如何插入，结构一致、不影响已有集。
  - 生成的 season.json 汇总本季集清单 + 季级连续性（season 起止世界状态）。
  - 续写的 ep04~ep08 串好 continuity 链路（inherited←上一集 outgoing）。

运行：python3 season_extend.py
"""
import os, json

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load(rel):
    with open(os.path.join(ROOT, rel), "r", encoding="utf-8") as f:
        return json.load(f)


def save(rel, data):
    p = os.path.join(ROOT, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    return rel


# 续写整季：ep04~ep08 的剧情骨架（仙侠·雪山救狐 第一季）
NEW_EPISODES = [
    {"ep": 4, "title": "狐族追兵", "duration_sec": 98,
     "scenes": [{"scene_id": "sr001_ep04_sc01", "location": "loc_snowmountain", "time": "night",
                 "shots": [
                     {"shot_id": "sr001_ep04_sc01_sh01", "duration_sec": 5.0,
                      "camera": {"type": "extreme_wide", "move": "crane_up", "focal_mm": 24},
                      "characters": ["ch_langshen"], "action_id": "act_standoff", "hash": "e4s01"},
                     {"shot_id": "sr001_ep04_sc01_sh02", "duration_sec": 4.0,
                      "camera": {"type": "low_angle", "move": "static", "focal_mm": 35},
                      "characters": ["ch_xuehu"], "action_id": "act_fox_transform", "hash": "e4s02"}]}],
     "outgoing": {"ch_xuehu": {"variant": "ch_xuehu_v_human", "location": "loc_temple",
                               "relation_to_langshen": "companion"}}},
    {"ep": 5, "title": "庙中夜话", "duration_sec": 102,
     "scenes": [{"scene_id": "sr001_ep05_sc01", "location": "loc_temple", "time": "night",
                 "shots": [
                     {"shot_id": "sr001_ep05_sc01_sh01", "duration_sec": 6.0,
                      "camera": {"type": "medium", "move": "push_in", "focal_mm": 50},
                      "characters": ["ch_langshen", "ch_xuehu"], "action_id": "act_dialogue", "hash": "e5s01"}]}],
     "outgoing": {"ch_xuehu": {"variant": "ch_xuehu_v_human", "location": "loc_temple",
                               "relation_to_langshen": "trusted"}}},
    {"ep": 6, "title": "下山赴约", "duration_sec": 95,
     "scenes": [{"scene_id": "sr001_ep06_sc01", "location": "loc_city_street", "time": "dusk",
                 "shots": [
                     {"shot_id": "sr001_ep06_sc01_sh01", "duration_sec": 5.0,
                      "camera": {"type": "wide", "move": "tracking_shot", "focal_mm": 35},
                      "characters": ["ch_langshen", "ch_xuehu"], "action_id": "act_walk_town", "hash": "e6s01"}]}],
     "outgoing": {"ch_xuehu": {"variant": "ch_xuehu_v_human", "location": "loc_city_street",
                               "relation_to_langshen": "trusted"}}},
    {"ep": 7, "title": "仇家现身", "duration_sec": 110,
     "scenes": [{"scene_id": "sr001_ep07_sc01", "location": "loc_city_street", "time": "day",
                 "shots": [
                     {"shot_id": "sr001_ep07_sc01_sh01", "duration_sec": 4.0,
                      "camera": {"type": "close_up", "move": "static", "focal_mm": 85},
                      "characters": ["ch_xuehu"], "action_id": "act_shock", "hash": "e7s01"}]}],
     "outgoing": {"ch_xuehu": {"variant": "ch_xuehu_v_human", "location": "loc_city_street",
                               "relation_to_langshen": "protective"}}},
    {"ep": 8, "title": "雪狐归山（季终）", "duration_sec": 120,
     "scenes": [{"scene_id": "sr001_ep08_sc01", "location": "loc_snowmountain", "time": "blizzard",
                 "shots": [
                     {"shot_id": "sr001_ep08_sc01_sh01", "duration_sec": 6.0,
                      "camera": {"type": "extreme_wide", "move": "crane_up", "focal_mm": 24},
                      "characters": ["ch_langshen", "ch_xuehu"], "action_id": "act_farewell", "hash": "e8s01"}]}],
     "outgoing": {"ch_xuehu": {"variant": "ch_xuehu_v_fox", "location": "loc_snowmountain",
                               "relation_to_langshen": "parted"}}},
]


def _ep_state(base, ep, key):
    """安全读取某集 continuity_state 的 inherited/outgoing（实体缺失时返回 {}）。"""
    try:
        d = load(f"{base}/episodes/ep{ep:02d}/episode.json")
        return d.get("continuity_state", {}).get(key, {})
    except FileNotFoundError:
        return {}


def build_season_layer(sid, season_id, episodes_meta):
    """生成 season.json：季级元数据 + 本季集清单 + 季起止连续性。"""
    base = f"series/{sid}"
    return {
        "season_id": season_id,
        "series_id": sid,
        "season_no": 1,
        "title": "第一季·雪中缘",
        "episode_count": len(episodes_meta),
        "episode_range": [episodes_meta[0]["ep"], episodes_meta[-1]["ep"]],
        "status": "in_production",
        "season_continuity": {
            "opening_state": _ep_state(base, episodes_meta[0]["ep"], "inherited"),
            "closing_state": episodes_meta[-1].get("outgoing", {}),
        },
        "episodes": episodes_meta,
    }


def main():
    sid = "sr001"
    series = load(f"series/{sid}/series.json")
    base = f"series/{sid}"

    # 1) 续写 ep04~ep08 的 episode.json（串 continuity 链路）
    existing = {e["ep"]: e for e in series["episodes"]}
    prev_outgoing = None
    new_metas = []
    # 取已有最后一集的 outgoing 作为 ep04 的 inherited（ep03 可能只有声明无实体，向前回退）
    for back in [3, 2, 1]:
        try:
            d = load(f"{base}/episodes/ep{back:02d}/episode.json")
            prev_outgoing = d.get("continuity_state", {}).get("outgoing", {})
            if prev_outgoing:
                break
        except FileNotFoundError:
            continue
    prev_outgoing = prev_outgoing or {}

    for ne in NEW_EPISODES:
        ep = ne["ep"]
        eid = f"{sid}_ep{ep:02d}"
        if ep in existing:
            continue
        ep_doc = {
            "series_id": sid, "ep": ep, "episode_id": eid, "title": ne["title"],
            "duration_sec": ne["duration_sec"], "fps": 24,
            "season_id": f"{sid}_s01",
            "continuity_from": f"{sid}_ep{ep-1:02d}",
            "continuity_state": {"inherited": prev_outgoing, "outgoing": ne["outgoing"]},
            "cast_in_episode": [{"char_id": "ch_xuehu", "variant": "ch_xuehu_v_human"},
                                {"char_id": "ch_langshen", "variant": "base"}],
            "scenes": ne["scenes"],
            "manifest_hash": f"ep_{eid}",
            "status": "parsing",
        }
        save(f"{base}/episodes/ep{ep:02d}/episode.json", ep_doc)
        prev_outgoing = ne["outgoing"]
        new_metas.append({"ep": ep, "episode_id": eid,
                          "path": f"episodes/ep{ep:02d}/episode.json",
                          "title": ne["title"], "duration_sec": ne["duration_sec"],
                          "status": "parsing", "hash": f"h{ep}",
                          "continuity_from": f"{sid}_ep{ep-1:02d}"})

    # 2) 合并集清单（原 3 集 + 新 5 集）
    all_meta = []
    for e in series["episodes"]:
        all_meta.append({"ep": e["ep"], "episode_id": e["episode_id"], "path": e["path"],
                         "title": e["title"], "duration_sec": e.get("duration_sec"),
                         "status": e.get("status"), "hash": e.get("hash"),
                         "continuity_from": e.get("continuity_from")})
    all_meta += new_metas
    all_meta.sort(key=lambda x: x["ep"])

    # 3) 生成 season 层
    season = build_season_layer(sid, f"{sid}_s01", all_meta)
    save(f"{base}/seasons/s01/season.json", season)

    # 4) 改 series.json：加 season 层索引，episodes 指向 season
    series["seasons"] = [{"season_no": 1, "season_id": f"{sid}_s01",
                          "path": "seasons/s01/season.json",
                          "episode_count": len(all_meta),
                          "episode_range": [1, len(all_meta)]}]
    series["episode_count"] = len(all_meta)
    series["_deprecated_episodesinline"] = "集清单已迁至 seasons/s01/season.json"
    save(f"{base}/series.json", series)

    print(f"✓ {sid} 已续写为完整一季：{len(all_meta)} 集（ep01~ep{len(all_meta):02d}）")
    print(f"✓ 新增 season 层：{base}/seasons/s01/season.json")
    print(f"✓ 季起止连续性：opening={season['season_continuity']['opening_state']}")
    print(f"              closing={season['season_continuity']['closing_state']}")
    print(f"✓ series.json 已加 seasons[] 索引（原有单季结构向上兼容）")
    # 校验连续性链路
    chain = []
    for m in all_meta:
        inh = _ep_state(base, m["ep"], "inherited")
        out = _ep_state(base, m["ep"], "outgoing")
        chain.append((m["ep"], inh.get("ch_xuehu", {}).get("variant") or
                      (inh.get("ch_xuehu", {}).get("form")),
                      out.get("ch_xuehu", {}).get("variant"),
                      m["status"]))
    print("\n连续性链路（ep: inherited→outgoing 的雪狐形态）:")
    for ep, i, o, st in chain:
        mark = "" if (i or o) else "  (仅声明,实体未建)"
        print(f"  ep{ep:02d}: {i} → {o}  [{st}]{mark}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
season_full.py — 两件事：
  A) 给仙侠 sr001 建第二季 seasons/s02，季首 continuity 接第一季 closing_state（雪狐归山→重逢）
  B) 给历史/都市/军事/动漫 sr002~005 各包一层 seasons/s01（把现有内联 episodes 汇总进季层，
     但保留 series.json 内联 episodes[]，保证 validate/build_manifest 向后兼容）

层级：workspace → series → season → episode → scene → shot
运行：python3 season_full.py
"""
import os, json
import core

ROOT = core.ROOT


def load(rel):
    with open(os.path.join(ROOT, rel), "r", encoding="utf-8") as f:
        return json.load(f)


def save(rel, data):
    p = os.path.join(ROOT, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    return rel


def _ep_state(sid, ep_global, key):
    try:
        d = load(f"series/{sid}/episodes/ep{ep_global:02d}/episode.json")
        return d.get("continuity_state", {}).get(key, {})
    except FileNotFoundError:
        return {}


# ---------- A) sr001 第二季：ep09~ep11（目录全局连续），季内 ep 序号 1~3 ----------
S2_NEW_EPISODES = [
    {"ep": 1, "global_ep": 9, "title": "狐影重现", "duration_sec": 108,
     "scenes": [{"scene_id": "sr001_ep09_sc01", "location": "loc_snowmountain", "time": "dusk",
                 "shots": [
                     {"shot_id": "sr001_ep09_sc01_sh01", "duration_sec": 6.0,
                      "camera": {"type": "extreme_wide", "move": "crane_up", "focal_mm": 24},
                      "characters": ["ch_langshen"], "action_id": "act_search", "hash": "s2e1s01"},
                     {"shot_id": "sr001_ep09_sc01_sh02", "duration_sec": 4.0,
                      "camera": {"type": "close_up", "move": "push_in", "focal_mm": 85},
                      "characters": ["ch_xuehu"], "action_id": "act_reappear", "hash": "s2e1s02"}]}],
     "outgoing": {"ch_xuehu": {"variant": "ch_xuehu_v_human", "location": "loc_snowmountain",
                               "relation_to_langshen": "reunited"}}},
    {"ep": 2, "global_ep": 10, "title": "前缘再续", "duration_sec": 112,
     "scenes": [{"scene_id": "sr001_ep10_sc01", "location": "loc_temple", "time": "night",
                 "shots": [
                     {"shot_id": "sr001_ep10_sc01_sh01", "duration_sec": 6.0,
                      "camera": {"type": "medium", "move": "push_in", "focal_mm": 50},
                      "characters": ["ch_langshen", "ch_xuehu"], "action_id": "act_dialogue", "hash": "s2e2s01"}]}],
     "outgoing": {"ch_xuehu": {"variant": "ch_xuehu_v_human", "location": "loc_temple",
                               "relation_to_langshen": "bonded"}}},
    {"ep": 3, "global_ep": 11, "title": "风雪同归（季终）", "duration_sec": 125,
     "scenes": [{"scene_id": "sr001_ep11_sc01", "location": "loc_snowmountain", "time": "blizzard",
                 "shots": [
                     {"shot_id": "sr001_ep11_sc01_sh01", "duration_sec": 7.0,
                      "camera": {"type": "extreme_wide", "move": "crane_up", "focal_mm": 24},
                      "characters": ["ch_langshen", "ch_xuehu"], "action_id": "act_together", "hash": "s2e3s01"}]}],
     "outgoing": {"ch_xuehu": {"variant": "ch_xuehu_v_human", "location": "loc_snowmountain",
                               "relation_to_langshen": "forever"}}},
]


def build_sr001_season2():
    sid = "sr001"
    # 第一季 closing（雪狐归山·狐形·parted）作为第二季 opening
    s1_closing = _ep_state(sid, 8, "outgoing")
    prev_inherited = s1_closing  # ep09 inherited = s01 closing
    metas = []
    for e in S2_NEW_EPISODES:
        g = e["global_ep"]
        # 写 episode.json（continuity_state.inherited = 上一集 outgoing）
        epd = {
            "ep": e["ep"], "global_ep": g, "season_no": 2,
            "episode_id": f"{sid}_ep{g:02d}",
            "title": e["title"], "duration_sec": e["duration_sec"],
            "status": "parsing", "hash": f"s2e{e['ep']}",
            "continuity_from": (f"{sid}_ep{g-1:02d}" if e["ep"] > 1 else f"{sid}_ep08"),
            "continuity_state": {"inherited": prev_inherited, "outgoing": e["outgoing"]},
            "cast_in_episode": [{"char_id": "ch_langshen", "variant": "base"},
                                {"char_id": "ch_xuehu", "variant": e["outgoing"]["ch_xuehu"]["variant"]}],
            "scenes": e["scenes"],
        }
        save(f"series/{sid}/episodes/ep{g:02d}/episode.json", epd)
        metas.append({"ep": e["ep"], "global_ep": g, "episode_id": epd["episode_id"],
                      "path": f"episodes/ep{g:02d}/episode.json", "title": e["title"],
                      "duration_sec": e["duration_sec"], "status": "parsing",
                      "hash": epd["hash"], "continuity_from": epd["continuity_from"]})
        prev_inherited = e["outgoing"]

    season2 = {
        "season_id": f"{sid}_s02", "series_id": sid, "season_no": 2,
        "title": "第二季·风雪同归",
        "episode_count": len(metas), "episode_range": [1, len(metas)],
        "status": "planned",
        "season_continuity": {
            "opening_state": s1_closing,                       # 接第一季季终
            "closing_state": S2_NEW_EPISODES[-1]["outgoing"],
            "prev_season_id": f"{sid}_s01",
            "prev_season_closing": s1_closing,
        },
        "episodes": metas,
    }
    save(f"series/{sid}/seasons/s02/season.json", season2)

    # 更新 series.json 的 seasons[] 索引
    series = load(f"series/{sid}/series.json")
    seasons = series.get("seasons", [])
    if not any(s.get("season_no") == 2 for s in seasons):
        seasons.append({"season_no": 2, "season_id": f"{sid}_s02",
                        "path": "seasons/s02/season.json",
                        "episode_count": len(metas), "episode_range": [1, len(metas)]})
    series["seasons"] = seasons
    series["season_count"] = len(seasons)
    save(f"series/{sid}/series.json", series)
    return season2


# ---------- B) sr002~005 各包一层 s01（保留内联 episodes 兼容校验） ----------
SEASON1_META = {
    "sr002": ("历史", "第一季·赤壁", 1),
    "sr003": ("都市", "第一季·霓虹", 1),
    "sr004": ("军事", "第一季·钢铁", 1),
    "sr005": ("动漫", "第一季·启程", 1),
}


def build_single_season(sid):
    series = load(f"series/{sid}/series.json")
    if series.get("seasons"):
        return None  # 已有季层，跳过
    genre, title, sno = SEASON1_META[sid]
    eps = series.get("episodes", [])
    first_ep = eps[0]["episode_id"] if eps else None
    last_ep = eps[-1]["episode_id"] if eps else None
    opening = _ep_state(sid, eps[0]["ep"], "inherited") if eps else {}
    closing = _ep_state(sid, eps[-1]["ep"], "outgoing") if eps else {}
    metas = []
    for e in eps:
        metas.append({"ep": e["ep"], "episode_id": e["episode_id"], "path": e["path"],
                      "title": e.get("title"), "duration_sec": e.get("duration_sec"),
                      "status": e.get("status"), "hash": e.get("hash"),
                      "continuity_from": e.get("continuity_from")})
    season = {
        "season_id": f"{sid}_s01", "series_id": sid, "season_no": sno,
        "title": title, "episode_count": len(metas),
        "episode_range": [metas[0]["ep"], metas[-1]["ep"]] if metas else [1, 1],
        "status": "in_production",
        "season_continuity": {"opening_state": opening, "closing_state": closing},
        "episodes": metas,
    }
    save(f"series/{sid}/seasons/s01/season.json", season)
    series["seasons"] = [{"season_no": sno, "season_id": f"{sid}_s01",
                          "path": "seasons/s01/season.json",
                          "episode_count": len(metas),
                          "episode_range": season["episode_range"]}]
    series["season_count"] = 1
    # 保留内联 episodes[]（校验器依赖它），仅加注说明
    series["_note"] = "episodes[] 内联保留以兼容校验器；季级元数据见 seasons/s01/season.json"
    save(f"series/{sid}/series.json", series)
    return season


def main():
    s2 = build_sr001_season2()
    print(f"✓ sr001 第二季 {s2['season_id']}「{s2['title']}」{s2['episode_count']}集")
    print(f"  opening 接 s01.closing: {s2['season_continuity']['opening_state']}")
    print(f"  closing(季终):          {s2['season_continuity']['closing_state']}")
    print("  连续性链路(雪狐形态):")
    for m in s2["episodes"]:
        d = load(f"series/sr001/episodes/ep{m['global_ep']:02d}/episode.json")
        inh = d["continuity_state"]["inherited"].get("ch_xuehu", {}).get("variant")
        out = d["continuity_state"]["outgoing"].get("ch_xuehu", {}).get("variant")
        print(f"    ep{m['global_ep']}(季内{m['ep']}): {inh} → {out}  [{d['status']}]")
    print()
    for sid in ["sr002", "sr003", "sr004", "sr005"]:
        s = build_single_season(sid)
        if s:
            print(f"✓ {sid} 补 season层 {s['season_id']}「{s['title']}」{s['episode_count']}集 "
                  f"range={s['episode_range']} (内联episodes保留)")


if __name__ == "__main__":
    main()

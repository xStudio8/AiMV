# -*- coding: utf-8 -*-
"""跨类型验证：仙侠/历史/都市/军事/动漫。
1) 引用完整性校验 2) 增量hash演示 3) 渲染manifest生成 4) 跨类型镜头语言后端映射演示
"""
import json, copy
import core

ROOT = core.ROOT

def hr(t): print("\n" + "=" * 56 + f"\n{t}\n" + "=" * 56)

# ---- 1. 引用完整性 ----
hr("1. 引用完整性校验 (跨5类型)")
ws, errs, warns = core.validate()
print(f"剧集数: {len(ws['series_index'])}  错误: {len(errs)}  警告: {len(warns)}")
for e in errs: print("  ✗", e)
for w in warns: print("  !", w)
if not errs: print("  ✓ 全部引用完整 (角色/变体/连续性链路/风格预设)")

# ---- 2. 增量hash：改备注 vs 改画面 ----
hr("2. 增量hash 演示 (改备注不重渲 / 改机位才重渲)")
shot = {"duration_sec": 4.5, "camera": {"type": "medium", "move": "push_in", "focal_mm": 50},
        "characters": ["ch_xuehu"], "action_id": "act_tend_wound", "dialogue_id": "dlg_1", "hash": "old"}
h1 = core.shot_hash(shot)
shot2 = copy.deepcopy(shot); shot2["hash"] = "changed_meta"; shot2["note"] = "改了备注"
h2 = core.shot_hash(shot2)
shot3 = copy.deepcopy(shot); shot3["camera"]["focal_mm"] = 85  # 改画面
h3 = core.shot_hash(shot3)
print(f"  原始hash        : {h1}")
print(f"  改备注/旧hash后 : {h2}  -> {'未变✓不重渲' if h1==h2 else '变了✗'}")
print(f"  改焦段50→85     : {h3}  -> {'变更✓触发重渲' if h1!=h3 else '未变✗'}")

# ---- 3. 渲染manifest ----
hr("3. 渲染调度清单 (跨类型, 按后端分组, 含dirty标记)")
tasks = core.build_manifest()
bybe = {}
for t in tasks: bybe.setdefault(t["backend"], []).append(t)
print(f"总镜头任务: {len(tasks)}")
for be, ts in bybe.items():
    genres = {}
    for t in ts: genres.setdefault(t["genre"], 0); genres[t["genre"]] += 1
    print(f"  后端[{be}] {len(ts)}镜头  类型分布={genres}")
dirty = [t for t in tasks if t["dirty"]]
print(f"dirty(画面hash与存储不符,需重渲): {len(dirty)}")
for t in tasks[:6]:
    print(f"  · {t['shot_id']} [{t['genre']}] be={t['backend']} cam_ue={t['camera_ue']} move={t['move_ue']} dirty={t['dirty']}")

# ---- 4. 跨类型镜头语言映射 ----
hr("4. 跨类型同一镜头语言→多后端映射 (可插拔后端验证)")
cam = core.load("schemas/camera_language.json")
demo = [("仙侠","close_up","push_in"),("历史","extreme_wide","crane_up"),
        ("都市","wide","tracking_shot"),("军事","low_angle","slowmo"),("动漫","low_angle","crane_up")]
for g, st, mv in demo:
    print(f"  {g:3} {st:12}/{mv:12} → UE:{cam['shot_type'][st]['ue']:22} move={cam['camera_move'][mv]['ue']:12} | Blender:{cam['shot_type'][st]['blender']}")

# ---- 5. 集间连续性验证 ----
hr("5. 集间连续性链路 (仙侠 sr001 ep1→ep2→ep3)")
s1 = core.load("series/sr001/series.json")
for ep in s1["episodes"]:
    cf = ep.get("continuity_from")
    print(f"  {ep['episode_id']} status={ep['status']:9} continuity_from={cf}")
    if cf:
        epd = core.load("series/sr001/" + [e for e in s1['episodes'] if e['episode_id']==cf][0]['path'])
        out = epd.get("continuity_state",{}).get("outgoing",{})
        print(f"      ← 继承上集outgoing: {out}")

# 落盘 manifest
out = {"generated": True, "task_count": len(tasks), "tasks": tasks}
with open(core._p("render_manifest.json"), "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=2)
print("\n✓ render_manifest.json 已生成:", len(tasks), "任务")

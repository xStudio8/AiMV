# -*- coding: utf-8 -*-
"""E02《寒玉秘闻》前端创作链实跑（第二章验收）。

对实战产出 novel_ep02.txt 跑前端四阶段全链，产物落 runs/ep02_hanyu/。
episode_front.json 过 episode.schema 口径校验后可直接交 015 装配。
"""
from __future__ import annotations

import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
# ep02 → drama → workflow → Scripts/MV（三层回退）
_MV = os.path.dirname(os.path.dirname(os.path.dirname(_HERE)))
if _MV not in sys.path:
    sys.path.insert(0, _MV)
_D = os.path.dirname(_HERE)  # drama 目录（front_chain.py 所在，非包）
if _D not in sys.path:
    sys.path.insert(0, _D)
sys.path.insert(0, _HERE)

import front_chain  # noqa: E402

NOVEL = r"D:\Project\Course\ai-video\UE+AI影视短剧课\实战产出_寒玉洞府\00_小说\novel_ep02.txt"

CHARACTERS = [
    {"character_id": "shenyan",
     "display": "沈砚",
     "arc": {"desire": "查明寒玉册与师父警告的真相",
             "obstacle": "寒玉册是收走持剑人剑心的锁",
             "price": "梦验与信任的崩塌：师父竟也是守锁人",
             "change": "从回师门认命转为主动砸锁"}},
    {"character_id": "duanjian",
     "display": "断剑（梦中）",
     "arc": {"desire": "不明", "obstacle": "不明", "price": "不明", "change": "不明"}},
    {"character_id": "shifu_trace",
     "display": "师父（笔迹/回声）",
     "arc": {"desire": "不明", "obstacle": "不明", "price": "不明", "change": "不明"}},
]

INVARIANTS = [
    "沈砚始终使用同一把旧剑（SK_JianXiu_01 + SM_Jian_01），不得换脸换剑",
    "寒玉册全程为同一本，册页刻痕只增不变（一痕→两痕）",
    "断剑只出现在梦中冰窟，且保持完整（E01 已碎）",
    "烛火为暖橘光源，与窗外月色冷白形成固定冷暖对比",
    "师门方向恒为西北，碎片震颤指向不变",
    "庙墙笔迹只属于师父，出现即触发剧情推进",
]

SCENES = [
    {
        "scene_id": "S01",
        "slug": "EXT. 下山古道 - 黄昏",
        "tags": ["road", "dusk", "outdoor"],
        "goal": "沈砚带寒玉册下山",
        "conflict": "册页无字却发烫",
        "turn": "刻痕成剑形，脑中响起师父之声",
        "dialogues": [
            {"id": "D_001", "speaker_id": "shenyan", "text": "剑不在手……在心？"},
        ],
        "action_lines": ["册页刻痕弯成一柄剑的形状"],
    },
    {
        "scene_id": "S02",
        "slug": "INT. 荒庙 - 夜",
        "tags": ["temple", "night", "indoor"],
        "goal": "借宿歇脚",
        "conflict": "梦中断剑完整立于石台并质问",
        "turn": "醒来后册页刻痕变为两道",
        "dialogues": [
            {"id": "D_002", "speaker_id": "duanjian", "text": "你以为你斩碎的是我？"},
        ],
        "action_lines": ["烛火摇了三摇，庙墙映出师父笔迹：守锁者，终为锁"],
    },
    {
        "scene_id": "S03",
        "slug": "INT. 荒庙 - 晨",
        "tags": ["temple", "dawn", "indoor"],
        "goal": "决定去向",
        "conflict": "袖中碎片震颤指向西北",
        "turn": "握紧旧剑转身——去砸锁",
        "dialogues": [],
        "action_lines": ["晨光进门，庙墙笔迹淡去"],
    },
]


def main():
    run_dir = os.path.join(_MV, "pipelines", "runs", "ep02_hanyu")
    catalog = os.path.join(run_dir, "asset_catalog.json")  # 寒玉资产四表（E01 资产复用）
    result = front_chain.run_chain(
        NOVEL,
        run_dir,
        title="寒玉秘闻",
        characters=CHARACTERS,
        invariants=INVARIANTS,
        scenes=SCENES,
        fps=24,
        target_duration_seconds=90,
        catalog_path=catalog,
    )
    print("[front_chain] E02 影子运行完成：")
    for key in ("rights", "bible", "script", "episode", "match"):
        print("  %s -> %s" % (key, result[key]))
    print("  episode_id: %s" % result["episode_id"])
    print("  fingerprint: %s" % result["fingerprint"][:16])
    return 0


if __name__ == "__main__":
    sys.exit(main())

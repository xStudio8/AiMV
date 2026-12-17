# -*- coding: utf-8 -*-
"""017-A 影子运行样例：对 sample/novel_sample.txt 跑前端四阶段全链。

产物落 runs/sample/（rights/bible/script/episode_front + 指纹），
episode_front.json 过 episode.schema 口径校验后可直接交 015 装配。

用法：
  python workflow/drama/sample/run_sample.py
"""
from __future__ import annotations

import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_DRAMA = os.path.dirname(_HERE)
_MV = os.path.dirname(os.path.dirname(_DRAMA))  # Scripts/MV（drama 的上一级）
if _MV not in sys.path:
    sys.path.insert(0, _MV)

# drama 桶无 __init__.py（非包），按文件路径导入 front_chain
_DRAMA = os.path.dirname(_HERE)
if _DRAMA not in sys.path:
    sys.path.insert(0, _DRAMA)

import front_chain  # noqa: E402

NOVEL = os.path.join(_HERE, "novel_sample.txt")

CHARACTERS = [
    {"character_id": "zhou",
     "display": "老周",
     "arc": {"desire": "安稳熬到退休", "obstacle": "捡到自己的工牌",
             "price": "直面被自己压抑的往事", "change": "选择面对"}},
    {"character_id": "guard_ghost",
     "display": "电梯里的咳嗽声",
     "arc": {"desire": "不明", "obstacle": "不明", "price": "不明", "change": "不明"}},
]

INVARIANTS = [
    "工牌只出现在老周身上，不转移给他人",
    "电梯只在无人看管时自行运行",
    "全程夜间，走廊应急灯为唯一常亮光源",
    "老周独居，无家人出场",
    "咳嗽声只属于老周本人",
    "顶楼从未在画面中出现",
]

SCENES = [
    {
        "scene_id": "S01",
        "slug": "INT. 停运电梯 - 夜",
        "tags": ["elevator", "night", "indoor"],
        "goal": "老周照常巡楼",
        "conflict": "捡到印着自己名字的工牌",
        "turn": "工牌背面多了一行小字",
        "dialogues": [
            {"id": "D_001", "speaker_id": "zhou", "text": "这卡……三天前就锁值班室了。"},
        ],
        "action_lines": ["应急灯闪烁，电梯门缓缓打开"],
    },
    {
        "scene_id": "S02",
        "slug": "INT. 走廊尽头 - 夜",
        "tags": ["corridor", "night", "indoor"],
        "goal": "确认工牌来历",
        "conflict": "背面出现『去顶楼』",
        "turn": "电梯自行打开",
        "dialogues": [
            {"id": "D_002", "speaker_id": "zhou", "text": "谁在上面？"},
        ],
        "action_lines": ["电梯里的咳嗽声与老周相同"],
    },
]


def main():
    run_dir = os.path.join(_MV, "pipelines", "runs", "sample")
    catalog = os.path.join(_HERE, "asset_catalog.json")
    result = front_chain.run_chain(
        NOVEL, run_dir,
        title="最后一班电梯",
        characters=CHARACTERS,
        invariants=INVARIANTS,
        scenes=SCENES,
        default_map="/Game/MV/Maps/MV_Stage_rainbow",
        fps=30,
        target_duration_seconds=60,
        catalog_path=catalog,
    )
    print("[front_chain] 影子运行完成：")
    for key in ("rights", "bible", "script", "episode", "match"):
        print("  %s -> %s" % (key, result[key]))
    print("  episode_id: %s" % result["episode_id"])
    print("  fingerprint: %s" % result["fingerprint"][:16])
    return 0


if __name__ == "__main__":
    sys.exit(main())

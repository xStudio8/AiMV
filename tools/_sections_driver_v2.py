# -*- coding: utf-8 -*-
"""v2 驱动: 三首歌循环, 每首生成 sections.json 并直接调用 mv_pipeline_sections.main()。
在 UE 编辑器 Python 里执行: exec(open(r'...').read())
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.normpath(os.path.join(HERE, ".."))
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)
PIPELINES = os.path.normpath(os.path.join(TOOLS, "pipelines"))
if PIPELINES not in sys.path:
    sys.path.insert(0, PIPELINES)

from mv_common import log  # noqa: E402

SONGS = ["秦王破阵歌", "青云之恋", "最初的翅膀"]
SONG_ROOT = os.path.normpath(os.path.join(TOOLS, "workflow", "s01_preprod", "examples"))
OUTFIT_MAP = os.path.normpath(os.path.join(TOOLS, "contract", "outfit_map.json"))


def load_outfit(name):
    """从 outfit_map.json 查角色/舞台配置; 无条目回退 Fritia。"""
    import json
    try:
        with open(OUTFIT_MAP, encoding="utf-8") as f:
            m = json.load(f).get(name) or {}
    except Exception as e:
        log("[DRV] outfit_map 读取失败, 回退默认: %r" % e)
        m = {}
    return {
        "CHAR_MESH": m.get("char_mesh") or "/Game/Characters/NPR/Fritia/Fritia",
        "STAGE_MAP": m.get("stage_map") or "/Game/MV/Maps/MV_Stage",
        "ACTOR_LABEL": m.get("actor_label") or "Fritia",
    }


def run_song(name):
    from pipelines.sections import mv_pipeline_sections as mps
    json_path = os.path.join(SONG_ROOT, name + ".json")
    if not os.path.isfile(json_path):
        log("[DRV] SKIP (no json): %s" % json_path)
        return 0
    log("[DRV] ===== song: %s =====" % name)
    # 必须覆盖 CONFIG: 否则段落会被灌进默认彩虹节拍目录 (污染旧资产)
    cfg = load_outfit(name)
    mps.CONFIG["MV_NAME"] = name
    mps.CONFIG["CHAR_MESH"] = cfg["CHAR_MESH"]
    mps.CONFIG["MUSIC"] = "/Game/MV/Music/%s音频" % name
    # 让 argparse 读到 --json 路径
    sys.argv = ["mv_pipeline_sections.py", "--json", json_path]
    try:
        mps.main()
        return 0
    except SystemExit as e:
        return int(e.code or 0)
    except Exception as e:
        log("[DRV] EXC: %r" % (e,))
        return 3


if __name__ == "__main__":
    only = sys.argv[1:] or SONGS
    results = {n: run_song(n) for n in only}
    failed = [n for n, c in results.items() if c != 0]
    log("[DRV] done, total=%d failed=%d (%s)" % (len(results), len(failed), ",".join(failed)))

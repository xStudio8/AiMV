# -*- coding: utf-8 -*-
"""按类型各选一首：导入 wav → /Game/MV/Music/，逐首跑 mv_pipeline_sections 建主序列+SEC。

基于 tools/_run_sections_for_songs.py，修正:
  - WAV 路径指向 Assets/mv/Music（原 Assets/Music 已迁移）
  - 只选有段落表(examples/<歌>.json)的 3 首类型代表
验收: /Game/MV/Music/<歌>音频 SoundWave + /Game/MV/Sequences/<歌>/ 主序列与 SEC_*。
"""
import os
import sys

import unreal

HERE = os.path.dirname(os.path.abspath(__file__))
SETUP = os.path.dirname(HERE)
sys.path.insert(0, SETUP)
sys.path.insert(0, os.path.join(SETUP, "pipelines"))

ROOT = os.path.dirname(os.path.dirname(SETUP))  # <工程根>

SONGS = [
    {
        "MV_NAME": "书剑长歌",
        "WAV": os.path.join(ROOT, "Assets", "mv", "Music",
                            "军事-书剑长歌", "书剑长歌.书生志.wav"),
        "JSON": os.path.join(SETUP, "workflow", "s01_preprod", "examples", "书剑长歌.json"),
    },
    {
        "MV_NAME": "青云之恋",
        "WAV": os.path.join(ROOT, "Assets", "mv", "Music",
                            "情-爱情-虐恋-微甜", "梦幻诛仙-青云之恋-爱情甜歌-女.wav"),
        "JSON": os.path.join(SETUP, "workflow", "s01_preprod", "examples", "青云之恋.json"),
    },
    {
        "MV_NAME": "最初的翅膀",
        "WAV": os.path.join(ROOT, "Assets", "mv", "Music",
                            "情-亲情-友情", "最初的翅膀-抒情版.wav"),
        "JSON": os.path.join(SETUP, "workflow", "s01_preprod", "examples", "最初的翅膀.json"),
    },
]

MUSIC_DIR = "/Game/MV/Music"
CHAR_MESH = "/Game/Characters/NPR/Fritia/Fritia"


def import_wav(wav_path, mv_name):
    """导入 wav 为 /Game/MV/Music/<MV_NAME>音频 (文件名即资产名)。"""
    tmp_name = "%s音频.wav" % mv_name
    dst_file = os.path.join(ROOT, "Temp", "mv_music_import", tmp_name)
    os.makedirs(os.path.dirname(dst_file), exist_ok=True)
    import shutil
    shutil.copyfile(wav_path, dst_file)

    asset_path = "%s/%s" % (MUSIC_DIR, tmp_name[:-4])
    if unreal.EditorAssetLibrary.does_asset_exist(asset_path):
        unreal.log("[DRV] music exists, reuse: %s" % asset_path)
        return asset_path
    task = unreal.AssetImportTask()
    task.filename = dst_file
    task.destination_path = MUSIC_DIR
    task.automated = True
    task.save = True
    task.replace_existing = True
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    if not unreal.EditorAssetLibrary.does_asset_exist(asset_path):
        raise RuntimeError("wav import failed: %s" % asset_path)
    unreal.log("[DRV] music imported: %s" % asset_path)
    return asset_path


def run_song(s):
    from pipelines.sections import mv_pipeline_sections as mps
    music = import_wav(s["WAV"], s["MV_NAME"])
    mps.CONFIG["MV_NAME"] = s["MV_NAME"]
    mps.CONFIG["CHAR_MESH"] = CHAR_MESH
    mps.CONFIG["MUSIC"] = music
    mps.CONFIG["STAGE_MAP"] = "/Game/MV/Maps/MV_Stage"
    sys.argv = ["mv_pipeline_sections.py", "--json", s["JSON"]]
    mps.main()


def main():
    import mv_log
    results = []
    for s in SONGS:
        print("[DRV] ===== song: %s =====" % s["MV_NAME"])
        try:
            run_song(s)
            results.append({"mv": s["MV_NAME"], "ok": True})
        except SystemExit as e:
            results.append({"mv": s["MV_NAME"], "ok": False, "error": repr(e)})
            print("[DRV] song %s exited: %r" % (s["MV_NAME"], e))
        except Exception as e:
            import traceback
            tb = traceback.format_exc()
            results.append({"mv": s["MV_NAME"], "ok": False, "error": repr(e), "tb": tb})
            print("[DRV] song %s FAILED: %r" % (s["MV_NAME"], e))
    rep = os.path.join(mv_log.log_dir(stage="s05_set"),
                       "run_sections_by_genre_report.txt")
    with open(rep, "w", encoding="utf-8") as f:
        for r in results:
            f.write("%s\t%s\t%s\n" % (r["mv"], "OK" if r["ok"] else "FAIL",
                                      r.get("error", "")))
            if "tb" in r:
                f.write(r["tb"] + "\n")
    print("[DRV] report -> %s" % rep)


main()

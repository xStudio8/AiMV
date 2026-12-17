# -*- coding: utf-8 -*-
"""驱动: 导入歌曲 wav -> /Game/MV/Music/, 逐首跑 mv_pipeline_sections 建主序列+SEC。
幂等: 资产已存在跳过导入; 序列已存在管线自身幂等。"""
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
        "MV_NAME": "秦王破阵歌",
        "WAV": os.path.join(ROOT, "Assets", "Music",
                            "古曲今唱", "秦王破阵", "国潮-秦王破阵歌-男声-战歌.wav"),
        "JSON": os.path.join(SETUP, "workflow", "s01_preprod", "examples", "秦王破阵歌.json"),
    },
    {
        "MV_NAME": "青云之恋",
        "WAV": os.path.join(ROOT, "Assets", "Music",
                            "情-爱情-虐恋-微甜", "梦幻诛仙-青云之恋-爱情甜歌-女.wav"),
        "JSON": os.path.join(SETUP, "workflow", "s01_preprod", "examples", "青云之恋.json"),
    },
    {
        "MV_NAME": "最初的翅膀",
        "WAV": os.path.join(ROOT, "Assets", "Music",
                            "情-亲情-友情", "最初的翅膀-抒情版.wav"),
        "JSON": os.path.join(SETUP, "workflow", "s01_preprod", "examples", "最初的翅膀.json"),
    },
]

MUSIC_DIR = "/Game/MV/Music"
CHAR_MESH = "/Game/Characters/NPR/Fritia/Fritia"


def import_wav(wav_path, mv_name):
    """导入 wav 为 /Game/MV/Music/<MV_NAME>音频 (文件名即资产名)。"""
    dst_dir = os.path.dirname(wav_path)
    tmp_name = "%s音频.wav" % mv_name
    # 先复制到工程临时目录以控制资产名
    dst_file = os.path.join(ROOT, "Temp",
                            "mv_music_import", tmp_name)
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
    for s in SONGS:
        unreal.log("[DRV] ===== song: %s =====" % s["MV_NAME"])
        try:
            run_song(s)
        except SystemExit as e:
            unreal.log("[DRV] song %s exited: %r" % (s["MV_NAME"], e))
        except Exception as e:
            unreal.log("[DRV] song %s FAILED: %r" % (s["MV_NAME"], e))
            import traceback
            unreal.log(traceback.format_exc())
    unreal.log("[DRV] all songs done")


main()

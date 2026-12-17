# -*- coding: utf-8 -*-
"""MV 渲染配置（与逻辑分离）。

render_mv.py 读取本文件的常量组装 MRQ Job。
改渲染质量/分辨率/输出目录只动这里, 不碰渲染逻辑。

多歌支持: 环境变量 MV_SONG=<歌名> 切换目标歌曲（需 Master 已存在）,
缺省渲染彩虹节拍。歌名必须与 /Game/MV/Sequences/<歌名>/ 目录一致。
"""
import os

# CVars 配置文件（最高画质档，出片时由 MRQ 注入；编辑器日常预览不受影响）
CVARS_FILE_REL = "Config/RenderMvHighQuality.txt"   # 相对 PROJECT_DIR

# 渲染输出根目录（相对 PROJECT_DIR）
OUTPUT_DIR_REL = "Saved/MV/Render"

# 歌名 -> Master 序列。角色名取自 config/character_presets/<歌名>.json 的 base_asset
# (与 mv_pipeline_batch S3 同口径); 彩虹节拍例外: 渲染 MMD 管线主序列(不在 Sections/)。
SONG_MASTER = {
    "彩虹节拍": "/Game/MV/Sequences/rainbow/MV_Master_SourMiku_Dance_0060-5516.MV_Master_SourMiku_Dance_0060-5516",
    "秦王破阵歌": "/Game/MV/Sequences/秦王破阵歌/Sections/MV_Master_CC3_Base_Plus.MV_Master_CC3_Base_Plus",
    "青云之恋": "/Game/MV/Sequences/青云之恋/Sections/MV_Master_Miku_ARP.MV_Master_Miku_ARP",
    "最初的翅膀": "/Game/MV/Sequences/最初的翅膀/Sections/MV_Master_Tifa_ARP.MV_Master_Tifa_ARP",
    "钢铁心跳": "/Game/MV/Sequences/钢铁心跳/Sections/MV_Master_CC3_Base_Plus.MV_Master_CC3_Base_Plus",
    "星海信笺": "/Game/MV/Sequences/星海信笺/Sections/MV_Master_Miku_ARP.MV_Master_Miku_ARP",
    "雪落长安": "/Game/MV/Sequences/雪落长安/Sections/MV_Master_lanruo.MV_Master_lanruo",
    "晴空便利店": "/Game/MV/Sequences/晴空便利店/Sections/MV_Master_Fritia.MV_Master_Fritia",
    "霓裳羽衣": "/Game/MV/Sequences/霓裳羽衣/Sections/MV_Master_SourMiku_ARP.MV_Master_SourMiku_ARP",
    "龙吟九霄": "/Game/MV/Sequences/龙吟九霄/Sections/MV_Master_LanYing.MV_Master_LanYing",
    "机械之心": "/Game/MV/Sequences/机械之心/Sections/MV_Master_iva.MV_Master_iva",
}

# 当前渲染目标歌（MV_SONG 切换; 未设置时默认彩虹节拍;
# 显式设置了未知歌名则直接报错, 避免静默渲错歌）
# 配置驱动: 设 MV_SONG_ID=<song_id> 时优先读 config/<song_id>/render.json 的
# master_seq（新歌上线路径）；未设时走旧 SONG_MASTER 表（兼容期保留）。
MV_SONG = os.environ.get("MV_SONG", "彩虹节拍")


def _resolve_sequencer_path():
    song_id = os.environ.get("MV_SONG_ID")
    if song_id:
        import json as _json
        _config_dir = os.path.normpath(os.path.join(
            os.path.dirname(os.path.abspath(__file__)),
            "..", "..", "config", song_id))
        _cfg = os.path.join(_config_dir, "render.json")
        if not os.path.isfile(_cfg):
            # 新歌可只给 suno_style.title；若 SONG_MASTER 已有同名序列则复用，
            # 否则继续显性失败，禁止静默渲到别的歌。
            _style = os.path.join(_config_dir, "suno_style.json")
            _title = None
            if os.path.isfile(_style):
                with open(_style, encoding="utf-8") as _f:
                    _title = (_json.load(_f) or {}).get("title")
            if _title in SONG_MASTER:
                return SONG_MASTER[_title]
            raise ValueError(
                "未知 MV_SONG_ID=%r（缺 %s，且 SONG_MASTER 无 title=%r）"
                % (song_id, _cfg, _title))
        with open(_cfg, encoding="utf-8") as _f:
            _seq = (_json.load(_f) or {}).get("master_seq")
        if not _seq:
            raise ValueError("render.json 缺 master_seq: %s" % _cfg)
        return _seq
    if MV_SONG not in SONG_MASTER:
        raise ValueError("未知 MV_SONG=%r，已知: %s" % (MV_SONG, ", ".join(sorted(SONG_MASTER))))
    return SONG_MASTER[MV_SONG]


if os.environ.get("MV_SONG_ID") is None and MV_SONG not in SONG_MASTER:
    raise ValueError("未知 MV_SONG=%r，已知: %s" % (MV_SONG, ", ".join(sorted(SONG_MASTER))))
SEQUENCER_PATH = _resolve_sequencer_path()

# 地图路径（渲染时加载的地图；须与序列相机所在舞台一致）
# MV_SONG_ID 走 config/<song_id>/layout.json 的 stage_map_path；MV_STAGE_MAP 为显式覆盖。
from mv_paths import stage_object_for  # noqa: E402
MAP_PATH = os.environ.get("MV_STAGE_MAP") or stage_object_for(
    os.environ.get("MV_SONG_ID") or None)

# 输出格式： "exr" | "png" | "mp4" | "prores"
OUTPUT_FORMAT = "mp4"

# 采样设置（MRQ 累积采样；与 TAA 叠加后渲染时间变长属预期代价）
SPATIAL_SAMPLE_COUNT = 16
TEMPORAL_SAMPLE_COUNT = 8

# 输出分辨率 / 帧率 (必须与工程全局 30fps、sections.json、render_mv.bat 一致,
# 否则成片会变速、时长与音乐不符)
OUTPUT_WIDTH = 1920
OUTPUT_HEIGHT = 1080
FRAME_RATE_NUM = 30
FRAME_RATE_DEN = 1

# 预热帧（Lumen 稳定）
WARMUP_FRAMES = 16

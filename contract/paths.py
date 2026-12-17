# -*- coding: utf-8 -*-
"""MV 管线常用路径配置（唯一事实源）。

模块功能：集中定义 MV 管线的磁盘与 /Game 路径常量及场景角色映射，供所有上层模块单一引用。
所有脚本从这里取路径, 改一次全局生效。游戏内资产用 /Game/... 原样引用;
磁盘路径均从 MV_ROOT 推导, 改工程位置只动 MV_ROOT。
"""
import os

# ============ 根路径 ============
# D:/Project/VirtualStudio/Scripts/MV (本文件在 contract/ 下一层)
MV_SETUP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# D:/Project/VirtualStudio
PROJECT = os.path.dirname(os.path.dirname(MV_SETUP))
CONTENT = os.path.join(PROJECT, "Content")
ASSETS = os.path.join(PROJECT, "Assets")
UPROJECT = os.path.join(PROJECT, "VirtualStudio.uproject")
UE_CMD = os.environ.get("MV_UE_CMD") or (
    r"D:\Unreal\UE_5.8\Engine\Binaries\Win64\UnrealEditor-Cmd.exe")

# ============ 外部工具（引擎外安装，仅此处允许绝对路径默认值；env 可覆盖） ============
PWSH_CMD = os.environ.get("MV_PWSH") or r"F:\tool\dev\PowerShell7\pwsh.exe"
BLENDER_CMD = os.environ.get("MV_BLENDER") or r"F:\tool\art\BlenderNPR\blender.exe"


def resolve(p):
    """配置/清单里的相对路径按 PROJECT 解析；绝对路径原样返回。"""
    if not p:
        return p
    return p if os.path.isabs(p) else os.path.join(PROJECT, p)

# ============ 歌曲配置（唯一事实源：Scripts/MV/asset/config/<song_id>/） ============
CONFIG_ROOT = os.path.join(MV_SETUP, "asset", "config")
SONG_ID_DEFAULT = "mv_001_neon"

# UE 官方 Virtual Studio Kit 舞台基底（只读源资产；生产副本只落在 /Game/MV/Maps）
OFFICIAL_STAGE_BASES = {
    "VirtualSet": "/Game/Virtual_Studio_Kit/Maps/VirtualSet",
    "TrackerlessStudio": "/Game/Virtual_Studio_Kit/Maps/TrackerlessStudio",
    "StudioA": "/Game/Virtual_Studio_Kit/Maps/StudioA",
    "StudioB": "/Game/Virtual_Studio_Kit/Maps/StudioB",
    "StudioC": "/Game/Virtual_Studio_Kit/Maps/StudioC",
    "StudioD": "/Game/Virtual_Studio_Kit/Maps/Studio_D",
    "StudioGYM": "/Game/Virtual_Studio_Kit/Maps/Studio_GYM",
}
DEFAULT_STAGE_BASE = OFFICIAL_STAGE_BASES["TrackerlessStudio"]

STAGE_CONFIG_FILES = (
    "suno_style", "character_pack", "rig_report", "anim_seq", "layout",
    "proc_config", "fx_config", "lighting_config", "camera_lock",
    "color_grade", "pp_settings",
)


def song_config_dir(song_id=SONG_ID_DEFAULT):
    """歌曲配置目录：Scripts/MV/config/<song_id>。"""
    return os.path.join(CONFIG_ROOT, song_id)


def song_config_file(song_id, key):
    """歌曲配置文件路径；key 不含 .json。"""
    if key not in STAGE_CONFIG_FILES:
        raise KeyError("未知阶段配置 %r，已知：%s" % (key, ", ".join(STAGE_CONFIG_FILES)))
    return os.path.join(song_config_dir(song_id), key + ".json")


def load_song_config(song_id=SONG_ID_DEFAULT, key=None):
    """读歌曲配置；key=None 时返回 {key: dict} 全量（只含存在的文件）。"""
    import json
    if key is not None:
        with open(song_config_file(song_id, key), encoding="utf-8") as f:
            return json.load(f)
    out = {}
    for k in STAGE_CONFIG_FILES:
        p = song_config_file(song_id, k)
        if os.path.isfile(p):
            with open(p, encoding="utf-8") as f:
                out[k] = json.load(f)
    return out


def layout_value(song_id, key, default=None):
    """从唯一配置源读取 layout.json 字段；缺配置/坏 JSON 返回 default。"""
    try:
        data = load_song_config(song_id or SONG_ID_DEFAULT, "layout")
    except (OSError, ValueError):
        return default
    return data.get(key, default)


def stage_base(song_id=None):
    """正式舞台的官方模板基底；只允许 OFFICIAL_STAGE_BASES 白名单。"""
    value = layout_value(song_id, "stage_base", None)
    if not value:
        return DEFAULT_STAGE_BASE
    allowed = set(OFFICIAL_STAGE_BASES.values())
    if value not in allowed:
        raise ValueError(
            "stage_base 必须是 UE 官方 Virtual Studio Kit 地图：%s；收到 %r"
            % (", ".join(sorted(allowed)), value))
    return value


def write_song_config(song_id, key, data):
    """校验后写回 JSON（带缩进、UTF-8），目录不存在自动创建。"""
    import json
    p = song_config_file(song_id, key)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return p


# ============ sections 数据（兼容旧脚本；新脚本优先 song_config） ============
SECTIONS_JSON = os.path.join(MV_SETUP, "workflow", "s01_preprod", "examples", "sections.json")


def sections_json(song_id=SONG_ID_DEFAULT):
    """按歌解析段落表：优先事实源 config/<song_id>/sections.json，
    缺失时回退 examples 示例（调用方可用返回值是否为示例路径判级）。"""
    p = os.path.join(song_config_dir(song_id), "sections.json")
    return p if os.path.isfile(p) else SECTIONS_JSON


# 事实源在 Scripts/MV/config/<song_id>/suno_style.json（见 song_config_dir）；默认回退 mv_001_neon
SUNO_STYLE_JSON = os.path.join(song_config_dir(), "suno_style.json")

# ============ 跨阶段中间产物 (s10 调色 -> s11 PostProcess) ============
SAVED_MV = os.path.join(PROJECT, "Saved", "MV")
COLOR_GRADE_JSON = os.path.join(SAVED_MV, "color_grade.json")   # s10 产出
PP_SETTINGS_JSON = os.path.join(SAVED_MV, "pp_settings.json")   # s11 合并后产出

# ============ 序列 ============
MV_NAME = "彩虹节拍"
SEQ_DIR = "/Game/MV/Sequences/%s" % MV_NAME                      # /Game 路径
MASTER_FRITIA = SEQ_DIR + "/MV_Master_Fritia.MV_Master_Fritia"
MASTER_LANRUO = SEQ_DIR + "/MV_Master_lanruo.MV_Master_lanruo"
SEC_DIR_GAME = SEQ_DIR + "/Sections"                              # /Game 路径
SEC_DIR_DISK = os.path.join(CONTENT, "MV", "Sequences", MV_NAME, "Sections")

def section_seq_game(sid):
    """SEC_<sid> 的 /Game 资产路径 (带对象名后缀, 可直接 load_asset)。"""
    return "%s/SEC_%s.SEC_%s" % (SEC_DIR_GAME, sid, sid)

# ============ 分阶段场景 (每类步骤认领一个 .umap, 并行步骤互不覆盖) ============
# 依据 Docs/AI音乐MV工业级工作流规范-UE.md: 白膜预演 / 正式舞台 / 逐歌独立舞台
# 互不干扰。只有真正读写关卡的步骤才加载地图; 序列/资产步骤不碰 .umap。
SCENES = {
    "block":   "/Game/MV/Maps/MV_Stage_Block",     # 6.1 白膜预演 (setup_mv_project 生成)
    "stage":   "/Game/MV/Maps/MV_Stage",           # 6.2-6.5 正式舞台 + 出片
    "chuying": "/Game/MV/Maps/MV_Stage_Chuying",   # 《最初的声音》独立舞台
}


def scene(role):
    """场景角色 -> /Game 包路径 (load_level 直接可用)。"""
    if role not in SCENES:
        raise KeyError("未知场景角色 %r, 已知: %s"
                       % (role, ", ".join(sorted(SCENES))))
    return SCENES[role]


def scene_object(role):
    """场景角色 -> 带对象名后缀的路径 (SoftObjectPath / does_asset_exist)。"""
    path = scene(role)
    return "%s.%s" % (path, path.rsplit("/", 1)[-1])


def configured_stage_map(song_id=None):
    """歌曲配置显式指定的正式舞台包路径；未配置时返回 None。"""
    return layout_value(song_id, "stage_map_path", None)


def stage_map_for(song_id=None):
    """歌曲配置指定的正式舞台包路径；缺配置时回退 scene('stage')。"""
    return configured_stage_map(song_id) or scene("stage")


def stage_object_for(song_id=None):
    """歌曲配置指定的正式舞台对象路径，供 MRQ SoftObjectPath 使用。"""
    path = stage_map_for(song_id)
    leaf = path.rsplit("/", 1)[-1]
    return path if "." in leaf else "%s.%s" % (path, leaf)


def scene_disk(role):
    """场景角色 -> 磁盘 .umap (静态校验用, 不依赖 unreal)。"""
    path = scene(role)
    return os.path.join(CONTENT, path[len("/Game/"):].replace("/", os.sep) + ".umap")


# ============ 地图 / 音乐 / 模型 ============
STAGE_MAP = scene_object("stage")   # 兼容旧脚本, 等价于 scene_object("stage")
MUSIC = "/Game/MV/Music/彩虹节拍音频"
CHAR_LANRUO = "/Game/Characters/NPR/LanRuo/lanruo_Apose"
DANCE_ANIM = "/Game/Characters/NPR/VMD/侠客行-all_bone_anim"

# ============ 渲染 ============
RENDER_CVARS = "Config/RenderMvHighQuality.txt"                   # 相对 PROJECT
RENDER_OUTPUT = "Saved/MV/Render"                                  # 相对 PROJECT

# ============ 舞台 Actor 标签 ============
CAMERA_ORDER = ("MV_Cam_Wide", "MV_Cam_Close", "MV_Cam_Side", "MV_Cam_High")
ACTOR_LANRUO = "LanRuo"
ACTOR_KEYLIGHT = "MV_KeyLight"

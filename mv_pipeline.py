# -*- coding: utf-8 -*-
"""
MV 制作流水线 · 兼容 shim（旧双管线调度已废弃）

本文件只转发到 Scripts/MV/ue/pipeline.py；CONFIG 区保留供历史追溯，
不再作为生产配置源，也不再执行 auto/mmd/ue 派发。生产入口必须带
--manifest 或 MV_HANDOFF，缺少交接包立即失败。

以下旧说明仅作历史参考：

两条管线, 模型与舞蹈完全解耦 (底层公共函数在 mv_common.py):

  1. UE 原生管线 (mv_pipeline_ue.py)
     UE 原生模型 (Mannequin 等) + 内置动作动画 → 音乐MV
     同骨架直接用; 异骨架需手工 IKRetargeter (填 RTARGETER)
  2. MMD / FBX 模型管线 (mv_pipeline_mmd.py)
     Blender FBX 模型 + 离线重定向后的内置动画 → 音乐MV
     GASP → Retargeted_GASP(标准骨架) → Retargeted_GASP_To_FBX(模型骨架)
     动画与模型同 Skeleton, Sequencer 动画轨直接播放, 不依赖运行时 RPFM

选择管线 (PIPELINE):
  "auto" : 按模型目录判断 —— CHAR_MESH 在 /Game/Characters/NPR/ 下走 MMD 管线, 否则走 UE 管线
  "mmd" / "ue" : 强制指定

运行 (先关闭 GUI 编辑器):
  UnrealEditor-Cmd.exe VirtualStudio.uproject -run=pythonscript
    -script="Scripts/MV/mv_pipeline.py" -nullrhi -unattended -nopause
结果: Saved/MV/Log/<YYYYMMDD>/MVPipe_MMD_result.txt | MVPipe_UE_result.txt
出片: Scripts/MV/render_mv.bat <MasterSeq> 1080 (需 GPU)
"""

# ============ 配置区：每支 MV 只改这里 ============
PIPELINE = "auto"          # "auto" | "mmd" | "ue"

# ---- MMD / FBX 模型管线配置 ----
# 分层: GASP 内置动画 -> Retargeted_GASP(标准骨架) -> Retargeted_GASP_To_FBX(模型骨架)
#       -> Sequencer 动画轨直接播放。动画与模型必须绑同一个 Skeleton, 无需运行时 RPFM。
# MASTER_SEQ=None 时自动派生: /Game/MV/Sequences/<MV名>/MV_Master_<模型名>
# 模型名取 CHAR_MESH 基名, 去 SK_ 前缀与 _Apose 后缀 (每模型一支 MV, 互不干扰)
CONFIG_MMD = {
    "MV_NAME": "彩虹节拍",
    # 舞台地图不在 CONFIG: 走 mv_paths.SCENES["stage"] (分阶段/逐歌场景见该注册表)
    "MASTER_SEQ": None,                                    # None = 自动: MV_Master_lanruo
    "CREATE_MASTER": True,                                 # True = 新建/复用主序列; False = 只加载已有主序列
    "CHAR_MESH": "/Game/Characters/NPR/Fritia/Fritia",  # Fritia (Blender FBX, 400 骨, 19/19 MMD 骨名)
    "ABP_POST": None,                                      # 离线重定向后不再依赖 ABP_Post 的 RPFM
    "DANCE_ANIM": "/Game/Characters/Motions/Retargeted_GASP_To_Fritia/M_Neutral_Walk_Loop_F",  # GASP 重定向到 Fritia 骨架
    "EXPR_ANIM": None,                                     # 合并版动画, 表情已含在内
    "CAM_SEQ": "/Game/MV/Motions/侠客行/侠客行_镜头",       # VMD 相机 LevelSequence, 没有就 None
    "MUSIC": "/Game/MV/Music/彩虹节拍音频",
    "SPAWN_LOC": (0.0, 0.0, 0.0),
    "SPAWN_YAW": 0.0,
    "ACTOR_LABEL": "Fritia",
    "FPS": 30,
}

# ---- UE 原生管线配置 (UE 模型 + 内置动作) ----
CONFIG_UE = {
    "MV_NAME": "NativeTest",
    # 舞台地图不在 CONFIG: 走 mv_paths.SCENES["stage"] (分阶段/逐歌场景见该注册表)
    "MASTER_SEQ": "/Game/MV/Sequences/NativeTest/MV_Master",
    "CHAR_MESH": "/Game/Characters/Mannequins/Meshes/SKM_Manny",
    "SOURCE_MESH": "/Game/Characters/Mannequins/Meshes/SKM_Manny",  # 与 CHAR_MESH 同骨架 → 零重定向
    "DANCE_ANIMS": [                                               # 内置动作(源骨架)
        "/Game/Animations/GASP/Animations/Walk/M_Neutral_Walk_Loop_F",
        "/Game/Animations/GASP/Animations/Run/M_Neutral_Run_Loop_F",
        "/Game/Animations/GASP/Animations/Jump/M_Neutral_Jump_Loop_Fall",
    ],
    "RETARGETED_PATH": "/Game/MV/Motions/Retargeted/NativeTest",
    "RTARGETER": "",        # 异骨架时必填(编辑器建好骨链的 IKRetargeter)
    "ACTOR_LABEL": "UE_Manny",
    "SPAWN_LOC": (0.0, 0.0, 0.0),
    "SPAWN_YAW": 0.0,
    "CAMERAS": [
        {"loc": (400.0, -400.0, 170.0), "yaw": 45.0, "focal": 35.0,
         "move": (-60.0, 40.0, -10.0)},    # 侧前全景, 缓慢推进
        {"loc": (0.0, -600.0, 150.0), "yaw": 0.0, "focal": 50.0,
         "move": (80.0, 0.0, 10.0)},       # 正面中景, 横移
        {"loc": (250.0, 250.0, 220.0), "yaw": 225.0, "focal": 24.0,
         "move": (0.0, 0.0, 0.0)},         # 后侧低角, 固定
    ],
    "MAX_SHOT_FRAMES": 240,
    "BEAT_CUT_FRAMES": 90,
    "CROSSFADE_FRAMES": 12,
    "BPM": 120,
    "LOOP_FILL": True,
    "MUSIC": "/Game/MV/Music/彩虹节拍音频",
    "FPS": 30,
    "DEFAULT_TOTAL_FRAMES": 3600,          # 无音乐时主序列兜底长度(帧)
    "LIGHTING": {
        "enabled": True,
        "key":  {"loc": (350.0, -350.0, 400.0), "intensity": 8000.0, "color": (1.0, 0.95, 0.88)},
        "rim":  {"loc": (-300.0, 300.0, 350.0), "intensity": 5000.0, "color": (0.85, 0.9, 1.0)},
        "fill": {"loc": (100.0, -450.0, 250.0), "intensity": 2000.0, "color": (1.0, 1.0, 1.0)},
        "post_exposure": 0.5,
    },
    "RENDER": None,
}
# ==================================================


def detect_pipeline(cfg):
    """已废弃：auto/mmd/ue 探测不再允许；请改用 UE 单一入口。"""
    raise SystemExit(
        "detect_pipeline 已废弃，不再按模型目录猜测管线；"
        "请改用 Scripts/MV/ue/pipeline.py --manifest <handoff_manifest.json>")


def derive_master_seq(cfg):
    """主序列按模型派生: /Game/MV/Sequences/<MV名>/MV_Master_<模型名>
    模型名 = CHAR_MESH 基名, 去 SKM_/SK_ 前缀与 _Apose 后缀
    (lanruo_Apose→lanruo, SK_iva→iva, SKM_Manny→Manny)"""
    name = cfg["CHAR_MESH"].rsplit("/", 1)[-1]
    low = name.lower()
    if low.endswith("_apose"):
        name = name[:-len("_apose")]
        low = name.lower()
    if low.startswith("skm_"):
        name = name[4:]
    elif low.startswith("sk_"):
        name = name[3:]
    return "/Game/MV/Sequences/%s/MV_Master_%s" % (cfg["MV_NAME"], name)



def main():
    """兼容入口：只转发参数到唯一 UE 入口，不执行任何旧派发。"""
    import os
    import sys
    _MV = os.path.dirname(os.path.abspath(__file__))
    if _MV not in sys.path:
        sys.path.insert(0, _MV)
    import ue.pipeline as pipeline
    return pipeline.main(sys.argv[1:])


if __name__ == "__main__":
    raise SystemExit(main())


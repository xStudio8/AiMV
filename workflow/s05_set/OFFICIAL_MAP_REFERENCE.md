# 官方案例地图参考（只读勘察）

> 本文是官方基底选择依据。`stage_base` / `stage_map_path` 已接入 `Scripts/MV/asset/config/<song_id>/layout.json`；
> 现有歌曲默认仍用 `TrackerlessStudio` 基底与 `/Game/MV/Maps/MV_Stage`，避免无确认地改变视觉基线。
> 数据来源：`Saved/MV/official_map_reference.json`（38 张图，2026-11-28 生成），
> 由 UE 5.8 commandlet 只读 `load_level` + `get_all_level_actors` 统计；灯强细节见 `Saved/MV/base_light_intensity.json`。
> 数量只统计当前已加载 Actor（世界分区/流式子关卡未强制加载，为下限）。

采集命令：

```powershell
& 'D:\Unreal\UE_5.8\Engine\Binaries\Win64\UnrealEditor-Cmd.exe' 'D:/Project/VirtualStudio/VirtualStudio.uproject' -run=pythonscript '-script=D:/Project/VirtualStudio/Saved/MV/probe_official_maps.py' -stdout -unattended -nosplash -nullrhi
```

`ContentExamples.uproject` 与 `VirtualStudio.uproject` 同根并共用 `Content/`，所以上表案例均可用同一份工程读到。

## 1. 总览（精选）

| 类别 | 地图 `/Game/...` | Actor | 相机 | 灯 | PPV | 雾 | 舞台网格 |
|---|---|---:|---:|---|---:|---:|---:|
| VS Kit | `Virtual_Studio_Kit/Maps/VirtualSet` | 9 | 0（含 CameraSwitcher BP） | 2 Directional（强度 5） | 1 unbound | 0 | 3 |
| VS Kit | `Virtual_Studio_Kit/Maps/TrackerlessStudio` | 1010 | 2 | 89 Spot（多为 45000 cd）+ Sky | 2 | 0 | 809 |
| VS Kit | `Virtual_Studio_Kit/Maps/StudioA` | 788 | 2 | 72 Spot | 1 | 0 | 503 |
| VS Kit | `Virtual_Studio_Kit/Maps/StudioB/C/D` | 489–601 | 1 | 52–74 Spot | 1 | 0 | 313–325 |
| VS Kit | `Virtual_Studio_Kit/Maps/Studio_GYM` | 157 | 0 | 1 Directional + Sky | 0 | 0 | 138 |
| AnimationSample | `AnimationSample/Episodes/02_intro_beta/Intro_Beta_Master_lvl` | 602 | 0 | 45 Spot + 33 Rect + 51 Point + 3 Dir + Sky | 2 | 1 | 323 |
| AnimationSample | `AnimationSample/Welcome_Level` | 26 | 1 | 1 Dir + Sky | 0 | 1 | 11 |
| AnimationSample | `AnimationSample/Assets/locations/Lvl_BetaRoom` | 93 | 0 | 0 | 0 | 0 | 91 |
| 对照 | `Maps/MV_Stage`（ContentExamples 自带，非 `/Game/MV/Maps/MV_Stage`） | 1025 | 10 | 91 Spot + Sky + 1 Point | 3 | 0 | 809 |
| PostProcess | `Maps/Level/Level_PostProcessing` | 279 | 0 | 16 Point + Dir + Sky | **26** | 1 | 186 |
| 灯光 | `Maps/Lighting/Lighting_Realtime` | 43 | 0 | 2 Point + Dir + 4 Spot + Rect + Sky | 2 | 1 | 10 |
| 三点灯 | `Maps/MHC_LightingPresets_nonRT/MHC_LightingPreset_Split` | 13 | 0 | Key 11.9 / Fill 1.5+0.5 / BG 5.57 / Ambient 0.15 | 1 | 0 | 2 |
| 三点灯 | `Maps/MHC_LightingPresets_nonRT/MHC_LightingPreset_Portrait` | 14 | 0 | Key1+2 各 29 / Top 1.5 / BG 30.3 / Sky / Ambient 2.5 | 1 | 0 | 2 |
| IBL | `Maps/MHC_LightingPresets_IBL/GR22_Rooftop`, `Downtown_Night` | 5–10 | 0 | Sky + Dir 或 6 Spot | 1 | 0 | 0 |
| Sequencer | `Maps/Animation/Sequencer` | 167 | 0 | Dir + Sky + Point | 0 | 0 | 18 |
| VFX | `Maps/VFX/Niagara_Particles` / `Niagara_Fluids` / `Niagara_Advanced_Particles` | 80–111 | 0 | 0–4 | 1 | 0–1 | 7–42 |
| 材质 | `Maps/Material/Material_Skin_SubsurfaceRendering` | 52 | 0 | 11 Spot | 1 | 0 | 18 |
| 材质 | `Maps/Material/Material_Substrate` | 289 | 0 | 14 Spot + Dir + Sky | 2 | 1 | 118 |
| 场景 | `Maps/Stylized_Kingdom` / `Maps/SunTemple` | 452 / 647 | 7 / 3 | 1 Dir / 21 Point+5 Spot | 2 / 4 | 1 | 391 / 553 |

`Content/Maps/MapTemplates/` 与 `Content/Maps/OpenWorldTemplate/` **没有 `.umap`**：前者只有 `SM_Template_Map_Floor.uasset` + 噪声贴图，后者只有 `LandscapeMaterial/`。
它们是可复用的地面/地表材质资产，不是可直接复制的舞台基底。

## 2. 「最初的声音」独立舞台基底选择

**选用 `/Game/Virtual_Studio_Kit/Maps/VirtualSet`，`duplicate_asset` 到 `/Game/MV/Maps/MV_Stage_Chuying`。**

理由（按重要性排序）：

1. **灯光不会毁掉既有标定。** `import_chuying_mv.py` 的四盏 `CHUYING_FillLight` 合计只有 32 cd（脚本 83–86 行明确记载 400/280 会把角色打成死白）。`VirtualSet` 只有 2 盏强度 5 的 DirectionalLight；而 `TrackerlessStudio`/`StudioA`/ContentExamples 自带 `MV_Stage` 都是 52–91 盏、单灯 2 500–45 000 cd 的 Spot 阵列，复制它们必然把这个 PBR 标定冲掉。
2. **它就是"独立舞台"语义。** Actor 标签为 `Floor`、`Target`、`CameraSwitcher`、`VirtualSetMediaInput1/2`、`VirtualSetScene` —— 虚拟摄影棚地面 + 目标点 + 机位切换 + 媒体输入，比空关卡或纯灯光预设更接近一支歌的独立舞台。
3. **已经有可用 PPV。** 1 个 unbound PPV：Histogram、min=max=1（锁定曝光）、Bloom 0.675、MotionBlur 0.5，与 `/Game/MV/Maps/MV_Stage` 的 `GlobalPostProcessVolume` 完全同参，视觉基线一致。
4. **不带雾、不带相机 Actor。** 不会和导入脚本生成的 4 台 `CHUYING_Cam_*` 抢机位，也不会引入雾导致渲染偏色。

**刻意不补三盏点光/聚光：** 基底 2 Directional + 导入脚本 4 Fill 已覆盖正面/侧面/背面；再加三点灯属于重复照明，是已记录过的过曝风险。最低限度只补 1 台 `CHUYING_Cam_Base` CineCameraActor 作为可独立打开时的默认机位（导入脚本仍按自己的标签生成 4 台正式机位，不冲突）。

## 3. 值得移植到 `MV_Stage` 的设置（配置驱动，默认不改视觉基线）

| 目标 | 来源 | 可移植内容 |
|---|---|---|
| 人物三点光 | `MHC_LightingPreset_Split` | Key 11.9 cd / Fill 1.5 + 0.5 cd / Background 5.57 cd / Ambient 0.15 cd，Spot 衰减 1000–2000；一套现成 Key/Fill/BG 命名与父级编组 |
| 人像特写光 | `MHC_LightingPreset_Portrait` | 双 Key 29 cd + Top 1.5 cd + Sky，半球场背景 `SM_HalfSphereBackground` |
| 打光命名/分层 | `Intro_Beta_Master_lvl` | `KEY_*` / `FILL_*` / `LAYOUT_*` / `PPV_Layout` 的前缀分层，方便按角色/场景批量关灯 |
| 灯光 + 雾组合 | `Lighting_Realtime` | 2 PPV + ExponentialHeightFog 的实景组合（雾强度需按 MV 调低，MV 目前刻意无雾） |
| 后处理对照 | `Level_PostProcessing` | 26 个 PPV 的分区做法；Histogram min 0.03 / max 8 的动态曝光与锁定曝光 min=max=1 的对照样板 |
| 相机机位 | `StudioA`、`TrackerlessStudio`、`Maps/MV_Stage` | 广角/特写/侧/高四机位布局（2–10 台 CineCameraActor）；`MV_Stage` 现用 `MV_Cam_Wide/Close/Side/High` |
| Sequencer | `Maps/Animation/Sequencer` | 官方 Sequencer 示例的轨道/绑定组织，供 Master 序列排错时对照 |
| 皮肤材质 | `Material_Skin_SubsurfaceRendering` | 11 Spot 的打光方式 + Subsurface 参数，供 MetaHuman 面部特写参考 |
| 舞台特效 | `Niagara_Particles` / `Niagara_Fluids` | 粒子/流体预设的 spawned 系统与 PPV 配合方式，供 s07_fx 取用 |
| 地面/地表 | `MapTemplates/SM_Template_Map_Floor`、`OpenWorldTemplate/LandscapeMaterial` | 只有资产没有地图；可作为舞台地面材质的备件 |

## 4. 边界

- `Content/Maps/MV_Stage.umap` 只是**对照资产**，绝不替换 `Content/MV/Maps/MV_Stage.umap`（MV 正式舞台固定用后者）。
- `contract/paths.py` 只提供官方基底白名单与歌曲配置解析；`verify_mv_pipeline.py` 允许渲染地图取自场景注册表或 `layout.json`。
- 切换基底必须同时设置 `stage_base` 与新的 `stage_map_path`，再运行 s05 建图步骤生成派生关卡；不删除、不移动、不覆盖任何现有资产。
- 官方资产只读：只允许 `duplicate_asset` 生成 `/Game/MV/Maps/` 下的新副本。

```json
{
  "stage_base": "/Game/Virtual_Studio_Kit/Maps/VirtualSet",
  "stage_map_path": "/Game/MV/Maps/MV_Stage_VirtualSet"
}
```

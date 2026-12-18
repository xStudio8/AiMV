# workflow/s11_render · 渲染

`render_config.py`（分辨率/帧率/输出/歌曲映射）与 MRQ 配置入口；本阶段不在此目录出片，由根 `render_mv.py` 调度。

## 模块职责

提供渲染配置、D4 渲染前置门禁、MRQ 配置与 SEQ/LVL 模板，以及 Blender 侧逐段抽帧/全量渲染与样片验收。成片由根 `render_mv.py` 调度 MRQ 产出。

## 关键文件与入口

- `render_config.py` — 纯常量 + `MV_SONG` 环境变量；无入口。
- `pp_config.py` — `python Scripts/MV/workflow/s11_render/pp_config.py`（纯 Python）；读 `suno_style.json`（缺时回退 `sections.json`）+ s10 的 `color_grade.json`，产出 `Saved/MV/pp_settings.json`。
- `pp_track.py` — S11-2b（UE Python）：`UnrealEditor-Cmd.exe <uproject> -run=pythonscript -script=<绝对路径>/pp_track.py -stdout -unattended -nosplash -nullrhi`；把 `sections[]` 的 8 个渲染效果字段（bloom / 3×景深 / 运动模糊 / 暗角 / AO / SSR）按帧边界写成 Master 相机组件的 `PostProcessSettings.<字段>` 属性轨（CONSTANT 键），保存 `/Game/MV/Sequences/彩虹节拍/MV_Master_Fritia`。UE 5.8 无 `MovieScenePostProcessTrack`，相机剪辑段也没有 post-process blend；属性轨是引擎原生机制（`MovieScenePropertyTrack.cpp` 自动打开 `bOverride_<字段>`）。改前把 .uasset 复制备份到 `Saved/MV/_Bak/`（带时间戳，不移动/删除资产）。只读复核：`Saved/MV/pp_track_verify.py`（新进程，报告 `Saved/MV/Log/<date>/pp_track_verify.json`）。
- `steps.py` — `@step("D4")` 渲染前置门禁 + `S11-1`（镜头锁定）/ `S11-2`（PostProcess 配置，`fix` 写关卡）/ `S11-4`（渲染产物质检）。S11-3 逐镜头渲染走根 `render_mv.py`。
- `ue/render_mv.py`（根目录下 `Scripts/MV/ue/`）— S11-3 的 MRQ 入口。
- `ue_mrq_render.py` — 编辑器内 `exec(open(...).read())`；`build_mrq_config()` / `render_section()` / `render_all()` / `main()`。
- `ue_seq_template.py` — `UnrealEditor-Cmd.exe <uproject> -run=pythonscript -script=<本脚本>` 或 `exec(open(...).read())`；SEQ/LVL 子序列模板批量生成；模块级 `main()`。
- `dcc_render.py` — `python workflow/s11_render/dcc_render.py`（抽帧版，默认 8 帧/段）/ `python workflow/s11_render/dcc_render.py -- --full`（全量）/ `blender5.3 -b --factory-startup --python workflow/s11_render/dcc_render.py -- --shot <i>`（单段）。
- `setup_exr_passes.py` — `blender5.3 -b --factory-startup --python setup_exr_passes.py`；EXR 多通道标准配置验证。
- `render_shots.py` — `python render_shots.py` / `--python render_shots.py -- --shot <i>`；8 段各抽 8 帧 PNG。
- `render_full.py` — `python render_full.py` / `--python render_full.py -- --shot <i>`；8 段全帧 PNG 长跑。
- `render_final_sample.py` — 模块级 `main()`；37 帧样片黑帧/亮度验收。
- `render_mv_frames.py` — `blender -b --python render_mv_frames.py`；各模型 Master 关键帧抽帧验收。

## 依赖与边界

- `pp_config.py` 只 import `contract/`（不 import unreal，不 import s10 代码，只读 s10 的 JSON 产物）；实际写关卡在支撑目录 `workflow/_ue_tools/config_pp.py`。
- `render_config.py` import `os` + `from mv_paths import scene_object`；`steps.py` import `unreal` + `workflow._runner.core/ue_helpers` + `mv_report`；`ue_mrq_render.py`/`ue_seq_template.py` import `os` + 可选 `unreal`；`dcc_render.py` import `bpy` + `mv_dcc_core as core`；`setup_exr_passes.py`/`render_final_sample.py` import bpy + `from three_point_light import ...`（跨阶段指向 s08_light）；`render_shots.py`/`render_full.py` import json/os/subprocess/sys，bpy 在函数内；`render_mv_frames.py` 仅 bpy/os。
- 越界：`setup_exr_passes.py` 与 `render_final_sample.py` 跨阶段 import `workflow/s08_light/three_point_light.py`。

## PostProcess 归属（2026-11-27）

- 调色（Color Grading / LUT / Tonemapper）→ `workflow/s10_color/colorist.py`；渲染效果（Bloom / DOF / Motion Blur / AO / SSR）→ 本阶段 `pp_config.py`。
- 原空的 `PostProcess.py` 已删除；UE PostProcess **不属于 s12_post**（外部合成）。
- S11-2 `fix`：运行 `--step S11-2 --action fix`（场景 `stage`）→ 写 `MV_PostProcess` 并保存关卡。不保存则 MRQ 独立进程从磁盘加载 .umap 时看不到该 Volume（曾误判为「PPV 对 MRQ 无效」）。
- UE 5.8 实测：17 个属性名全部存在，但 `override_*` 位默认 `False`；只写值不写 override 位等于没写。`config_pp.apply()` 会同步打开 override，`validate` 会检查 `overrides_off`。
- UE 5.8 量程/类型：`film_slope` 是 float；`screen_space_reflection_intensity` 是 0..100；`Vector4` 不可迭代，读回按 `.x/.y/.z/.w` 取。
- S11-2 的 `fix` 现在会同时跑主档写入、S11-2b 逐段写轨和 S11-2c 出镜名单（不再需要手动执行 `pp_track.py` / `stage_cast.py`）；报告里看 `pp_tracks` / `pp_keys` / `master_saved` / `cast_shown` / `cast_hidden` / `cast_level_saved`。单独手动运行仍可用于只重写属性轨。
- S11-2c `stage_cast.py`（2026-11-29/30）：读 `asset/config/<song_id>/character_pack.json`（`MV_SONG_ID` 优先，否则从 `pp_settings.json::meta.energy_source` 反推），只把名单内的角色设为可见、其余隐藏并保存关卡。出镜候选含 `SkeletalMeshActor` 与 `BP_*_C`（MV_Stage 里 Ada/Aera/Judge/Kellan/Taro 这类 BP 角色同样会出镜）；名单匹配为 0 或缺清单时不动任何角色并返回 warning，避免空舞台。报告落 `Saved/MV/Log/<date>/misc/stage_cast.json`（内嵌在 S11-2 fix 里也会写），复核 `Saved/MV/verify_stage_cast.py`。改前备份 `Saved/MV/_Bak/MV_Stage_before_cast_<时间戳>.umap`。
- 《彩虹节拍》主角切换为关卡里真实存在的 `SourMiku_Dancer`（网格 `/Game/MV/_AnimProbe2/SourMiku_Dance_0060-5516`），舞蹈为同骨架的 `..._Anim`（181.87s，play_rate=0.849 铺满 6426 帧）。Sequencer 绑定必须在 **GUI 编辑器 Python 控制台**执行 `Scripts/MV/pipelines/bindings/bind_rainbow_sourmiku_dance.py`：commandlet 会话无法解析 possessable，写入报告 `Saved/MV/bind_rainbow_sourmiku_dance.json` 才算完成。在此之前渲染只有出镜切换、没有舞蹈轨。
- S11-2b（2026-11-28）：字段可用性先用 `Saved/MV/pp_track_fields_probe.py` 只读探测（报告 `pp_track_fields_probe.json`，verdict `USABLE`）。`pp_track.py` 给 8 个相机组件 binding 各写 8 条 float 属性轨（64 轨 × 7 键 = 448 键），帧边界 0/450/1500/2250/3300/4350/5400，CONSTANT 插值。`MV_Master_Fritia` 每次改前复制备份为 `Saved/MV/_Bak/MV_Master_Fritia_before_pp_track_<时间戳>.uasset`。新进程 verify 逐字段对账 `pp_settings.json`。重复运行幂等。

## 已知限制

- 主档（`merged[]`，颜色/AO/SSR/运动模糊等）仍由 S11-2 写 `MV_PostProcess`；逐段覆盖 `pp_track.py::FIELDS` 的 8 个字段（bloom / 3×景深 / 运动模糊 / 暗角 / AO / SSR）。高潮段（energy≥0.75）运动模糊 -0.1、暗角 +0.05；AO/SSR 逐段沿用主档值。未列入 FIELDS 的效果全片共用主档。
- `ue_mrq_render.py` 第 104 行在 `def main()`（第 108 行）之前就调用 `main()`，导入即 NameError；其 docstring `-script` 仍是旧 `ue/` 路径。
- `render_final_sample.py` EXR 双视图问题已降级为只 WARN 不计入验收；`setup_exr_passes.py` Motion Vector/Volume 为 SKIP、EEVEE 多通道只写 Beauty。
- `render_full.py`/`dcc_render.py` 断点续渲靠文件大小 >10000 跳过；`render_shots.py`/`render_full.py` 用 subprocess 段隔离防 OOM；`render_mv_frames.py` 缺 master 则 SKIP。
- README 曾列 `build.py` 但磁盘上不存在。

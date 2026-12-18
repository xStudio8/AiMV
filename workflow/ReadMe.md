# workflow · 阶段化实现根目录

12 个 `sNN_<name>/` 阶段包 + `_runner/` 调度入口。阶段注册表与元数据在 `ue/stages/registry.py`；本目录只放各阶段实现。

## 关键文件与入口

- `__init__.py` — 兼容 shim，转发 `ue.stages.registry`（保留一个发布周期）。
- `__main__.py` — `python -m workflow` 入口，调用 `main(sys.argv[1:])`（`main` 由 shim 星号导入提供）。
- `_runner/run_stage.py` — UE commandlet 阶段步骤调度入口，参数走 `MV_STAGE_ARGS` JSON 数组；各阶段 steps 模块逐个 try/except 加载（坏阶段不炸 runner）。
- `_runner/config_steps.py` — 四动作（validate/inspect/correct/fix）配置类步骤公共工厂。
- `_runner/ue_helpers.py` — 跨 ≥2 阶段共享的 UE helper 单实现。
- `s01_preprod/` … `s12_post/` — 12 个阶段包；状态 active/planned/thin 见 `ue/stages/registry.py STAGES`。
- `_ue_tools/config_pp.py` — UE PostProcess 唯一写入口（写关卡 MV_PostProcess 并保存）。

## 依赖与边界

- 依赖方向 `contract/ ← tools/dcc_blender/ ue/ ← workflow/ ← pipelines/`；workflow 只 import `contract/` 与本包内文件。
- **阶段之间不互相 import**；跨阶段装配放 `pipelines/`，只读验收放 `qa/`。
- 阶段包固定四件套：`__init__.py` / `steps.py` / `dcc_*.py` / `ue_*.py`（planned 阶段只有 `__init__.py`）。

## 各阶段职责与实际文件（2026-11-29 对账）

| 阶段 | 职责 | 实际文件 |
|---|---|---|
| s01_preprod | 分镜/节奏/音乐对齐（纯数据） | `steps.py`、`suno_parse.py`、`suno_style_from_sections.py`、`detect_bpm.py`、`beat_snap.py`、`shot_breakdown.py`、`dcc_breakdown.py`、`examples/` |
| s02_model | 角色与道具（FBX 导入/捏脸/换装/Morph） | `steps.py`、`build.py`、`adapters/{mmd,chuying,cc5,humgen}/`、`metahuman/`、`mpfb/`、`ue_material/`、`wardrobe/`、`post_import_check.py` |
| s03_rig | Rig 标准化与绑定 | `steps.py`、`setup_standard_rig.py`、`mv_02_rig_standard.py`、`dcc_bindings.py`、`rig_library_setup.py` |
| s04_anim | 骨架与动画一致性 + 动画重定向 | `steps.py`、`build.py`、`dcc_anim.py`、`bind_all_chars.py`、`verify_char_bind.py`、`retarget/`、`debug/` |
| s05_set | 舞台场景骨架与标准化 | `steps.py`、`build.py`、`dcc_build.py`、`dcc_layout.py`、`enforce_collections.py`、`mv_04_set_standard.py`、`master_ui_guard.py` |
| s06_pcg | PCG 散布配置（四动作走 config_steps 工厂） | `steps.py`、`proc_gen.py` |
| s07_fx | 特效槽位配置（同工厂） | `steps.py`、`fx_artist.py` |
| s08_light | 灯光模板与三点布光 | `steps.py`、`build.py`、`three_point_light.py`、`relight_all_stages.py` |
| s09_camera | 相机对位与 LookAt 修复 | `steps.py`、`build.py`、`dcc_cams.py`、`mv_master_cams.py`、`refine_shot_cams.py`、`fix_camera_lookat.py`、`fix_chuying_camera_aim.py` |
| s10_color | light tone → 全片主调色档 | `steps.py`、`colorist.py` |
| s11_render | 渲染门禁 + MRQ/PP 配置 | `steps.py`、`render_config.py`、`pp_config.py`、`pp_track.py`、`stage_cast.py`、`ue_seq_template.py`、`ue_mrq_render.py`、`setup_exr_passes.py`、`render_*.py`、`dcc_render.py` |
| s12_post | 合成/字幕/交付命令生成 | `steps.py`、`compositor.py`、`subtitle.py`、`deliver.py` |
| s13-剪辑 | 预留位（剪辑链由 s12_post 承担） | `_README.md` |

辅助：`_runner/`（调度 + config_steps 工厂）、`_ue_tools/config_pp.py`、
`_shared/`（预留，当前无代码）、`s06_procedural/`（历史名，已并入 s06_pcg）。

## 数据契约：`suno_style.json`（实际字段，以磁盘样例为准）

`s01_preprod/suno_style_from_sections.py` 产出，`s11_render/pp_config.py` 与
`pipelines/orchestration/build_song_stages.py` 消费：

- `song_id` / `title` / `bpm`（正整数）/ `duration_sec` / `fps`
- `sections[]`：`{id, energy(0..1 归一), }`（energy 来源见 `energy_source` 字段）
- `lyrics[]`：`{t, line}`（s12 字幕消费）
- `audio_file`、`mood_curve`（模板占位，当前无消费方）、`style_tags`（同前）、
  `energy_source`（audio:… / light_proxy / flat_audio_proxy:0.5）

## 人工闸门

| 位置 | 确认内容 | 失败回退 |
|---|---|---|
| s01 结束后 | 听审出歌质量 | 回 s01 重新出歌 |
| s02 换装后 | 角色外观预览 | 回 s02 重新匹配 |
| s09 锁镜头 | 镜头预览（锁后 dirty=true 会被 s11-1 门禁拦截） | 回 s09 重调机位 |

## 已知限制

- 灯光实际"全片以最后一段的灯光为准"（build.py 注释自曝），逐段灯光插值未实现。
- energy 三刻度：sections.json [1,5]（契约 + `contract/shot_plan` + `suno_parse` 统一 1-5）、suno_style [0,1]、light_presets [1,10]
  （sections_fill 调用点已做 ×2 换算）；s01 归一 energy 若回流 sections.json 需统一刻度。
- `mood_curve` / `style_tags` 生产了但无消费方；`colorist.py` 不读 suno_style（仅凭
  sections light tone 选档），ReadMe 历史描述"依据情绪曲线调色"按现状理解。
- 已知越界：`s09_camera/mv_master_cams.py`、
  `s11_render/setup_exr_passes.py` 与 `render_final_sample.py` 跨阶段 import
  `s08_light/three_point_light.py`（该文件现为 `tools/dcc_blender/lighting.py` 兼容层）；
  `s05_set/dcc_build.py` 已改为直接使用共享 `dcc_blender.lighting`，不再跨阶段 import；
  `s09_camera/steps.py` 动态 import `s02_model/adapters/chuying`。

---

*最后更新：2026-11-29*

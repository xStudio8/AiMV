# contract · 纯数据契约层

## 模块职责
Blender 与 UE 之间共享的纯数据定义与路径事实源：handoff 清单、角色预设、段落表、工程路径。只做定义、校验与 JSON 读写，不 import `unreal` / `bpy`、不启动任何进程；上层模块从这里取单一事实源。

## 关键文件/入口
- `handoff.py` — `HandoffModel` / `validate_handoff()` / `write_manifest()` / `load_manifest()`：Blender→UE `manifest.json` 的唯一格式与校验，非法抛 `ManifestError`。
- `character_preset.py` — `CharacterPreset` / `validate_character_preset()` / `write_character_preset()` / `load_character_preset()`：歌曲→角色预设（模型/捏脸/换装/材质/槽位）格式与校验，非法抛 `PresetError`。
- `sections.py` — `load()` / `validate()` / `to_frames()` / `frame_table()` / `split_shots()` / `section_length_frames()` / `master_seq_path()`：段落表校验、秒→帧、镜头切分与帧表；`cli()` 提供离线 `--check`。
- `shot_plan.py` — 镜头事件计划唯一事实源：`beats_for_energy()` / `role()` / `plan_section_shots()` / `plan_song_shots()` / `validate_plan()`；energy 1–5（1–2→8拍、3→4拍、4–5→2拍），缺失回退 light（cold=0/neutral=8/warm=4）；CLI `python -m contract.shot_plan --check <sections.json> [--frame-end N] [--json]`。
- `drama_sections.py` — 短剧分场契约 `DramaScript` / `Shot`：标题、fps、逐镜时长与帧区间校验，原子写盘 `dump`，容错读取 `load`；`safe_shot_name()` 统一 TTS wav 与 lipsync 资产名（不 import unreal）。
- `drama_asset_catalog.py` — 短剧资产索引/匹配：DuckDB 可选，缺 duckdb 自动落 JSON；扫描清单 `assets`/`id` 归一化，输出 `shot_assets.json`。
- `paths.py` — `MV_SETUP` / `PROJECT` / `ASSETS` / `CONTENT` / `UE_CMD` / `UPROJECT` / `SCENES` / `section_seq_game()` / `scene()` / `scene_object()` / `scene_disk()`：磁盘与 `/Game` 路径常量、场景角色映射；`MV_UE_CMD` 可覆盖 `UE_CMD`。
- `standards.py` / `standards/*.json` — 官方标准配置契约：`blender_standard.json`（MMD 比例/帧率/FBX 轴与缩放）、`ue_standard.json`（帧率/相机/渲染/场景）、`rig_standard.json`（骨架/骨名/链末端）、`stages_standard.json`（阶段 id/状态）。`check_all()` 用 AST 只读比对源码字面量，失败即报出 expected/got。
- `outfit_map.json` / `outfit_preset_map.json` / `character_preset.schema.json`：随 git 的数据文件（换装映射、预设 schema）。⚠ `outfit_preset_map.json` 当前无消费方（`outfit_map.json` 被 `ue/assemble_song_master.py` 读）。
- `beats.py` — 节拍→拍点强度表纯模块（energy 加权、bpm fallback），含 selftest；被 `tools/_audio_driver_editor.py` 委托。
- `light_presets.py` / `light_presets.json` — 舞台灯光模板单一事实源（`mv-light-presets/v1`，cold/neutral/warm × energy 区间）；被 `workflow/s08_light/{build,steps}.py`、`verify_mv_pipeline.py` 消费；CLI `--check`。
- `mv_library_contract.py` + `mv_library.csv` + `mv_tag_dictionary.csv` — CSV 资产库标签词表与加载/校验（dance 必填 bpm/beats_length），直接运行自检；被 `pipelines/song/mv_song_match.py`、`pipelines/tests/test_mv_library_contract.py` 消费。
- `song_checks.json` — 每首歌 S0..S4 检查的 defaults/skip/expect 配置（`mv-song-checks/v1`）；被 `mv_pipeline_batch.py --checks` 或 `MV_SONG_CHECKS` 读取。

## 依赖与边界
- 依赖方向最底层：`contract/ ← tools/dcc_blender/ ue/ ← workflow/ ← pipelines/`；`qa/` 只读，可调任意层。
- 允许被 `tools/dcc_blender/`、`ue/`、`workflow/`、`pipelines/`、`qa/` 与根入口 import；本目录**不得** import `unreal`、`bpy`，不得启动 Blender / UE 进程。
- 两侧都要用的东西必须提到这里，不得在 `ue/` 或 `tools/dcc_blender/` 各写一份（AGENTS.md 依赖规则 2）。

## 命令/用法
- 段落表离线校验：`python -m contract.sections --check <sections.json>`（源码 `cli()` 的 `--check/--json`，失败退出 1）。
- `song_checks.json`：`mv-song-checks/v1`，`defaults` 定义每首歌默认要跑的 S0..S4 检查（kind = sections_valid / preset_valid / anim_assets / sequence_assets / music_asset）；`songs.<歌名>` 可写 `skip: [id]` 跳过某项、`checks: [...]` 全量替换、`expect: {id: {key: value}}` 追加期望值（如 `{"S0": {"sections": 7}}`）。由 `mv_pipeline_batch.py --checks <path>` 或 `MV_SONG_CHECKS` 读取。
- 其余模块只作为 import 使用，无独立 CLI。

## 已知限制
- `sections.to_frames()` 用 `int(d["fps"])`，非整 fps 会截断（工程统一 30fps，源码已注明）。
- `handoff.validate_handoff()` 只检查贴图文件存在性，不校验 FBX 内容。

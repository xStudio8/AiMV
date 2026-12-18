# character_presets · 歌曲角色预设数据

## 模块职责
歌曲 → 角色预设的源码化数据（随 git 走），每首歌一个 JSON，记录基础模型、捏脸/换装参数、Groom、材质与槽位引用。本目录只有数据、没有 Python 代码；格式由 `contract/character_preset.py` 定义并校验。

## 关键文件/入口
- `彩虹节拍.json` — `preset_id=rainbow`、`source=metahuman`、`base_asset=/Game/Characters/NPR/Fritia/Fritia`；`provenance.tool=migration-from-outfit_map`（从旧 outfit_map 迁移，face/body/outfit 多为空）。
- `最初的翅膀.json` / `秦王破阵歌.json` / `青云之恋.json` — 其余三首歌的同构预设。
- 字段（取自 `contract/character_preset.py` 的 `CharacterPreset`）：`preset_id` / `version` / `source` / `base_asset` / `face` / `body` / `outfit` / `groom` / `materials` / `slots` / `provenance` / `preset_sha256`。
- 读取方：`pipelines/orchestration/mv_pipeline_song.py` 的 `_preset_path()` 拼 `<歌名>.json`，S1 阶段调 `character_preset.load_character_preset()` 校验；`--real` 时再跑 `workflow/s02_model/character/apply_preset_headless.py`（`MV_SONG` 环境变量）。

## 依赖与边界
- 纯数据层，可被 `contract/character_preset.py`（校验）、`pipelines/orchestration/mv_pipeline_song.py`（S1）、`pipelines/` 与 qa/ 读取。
- 本目录**不得**放可执行代码，也不得 import `unreal` / `bpy`；新增歌曲需同时提供 `workflow/s01_preprod/examples/<歌名>.json` 段落表（彩虹节拍用别名 `sections.json`）。
- 格式变更必须同步 `contract/character_preset.py` 的 `SCHEMA_VERSION` 与校验规则。

## 命令/用法
- 校验某歌预设（S1）：`python Scripts/MV/pipelines/orchestration/mv_pipeline_song.py --song 彩虹节拍`（源码 docstring 用法）。
- 真实写入 UE 参数：`python Scripts/MV/pipelines/orchestration/mv_pipeline_song.py --song 彩虹节拍 --real`（S1 调 `apply_preset_headless.py`）。
- 只打印计划：`python Scripts/MV/pipelines/orchestration/mv_pipeline_song.py --song 彩虹节拍 --dry`。

## 已知限制
- 现有预设的 `preset_sha256` 为空字符串，校验器允许空值，因此没有内容完整性保护。
- `source` 只接受 `mutable` / `metahuman` / `cc5` / `xcc`（`contract/character_preset.py` 的 `_SOURCES`），`version` 必须为 1。

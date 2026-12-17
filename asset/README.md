# asset · 中间层资产库（风格匹配数据源）

`asset/` 存放 `Scripts/MV` 的中间层资产；`library_manifest.json` 是"歌曲风格 → 库条目"匹配的数据源，按类别分组：
`fx / lighting / scenes / cameras`。每条目含 `name`、资产路径（`asset`/`level`）、
`tags`（`genres` 列表、`moods` 列表、`energy` 区间）与 `default` 回退标志。

## 消费方与打分规则
- 打分实现：`Scripts/MV/mv_match.py`（统一模块）——genre 命中 +2、mood 每命中 +1、
  energy 区间命中 +1；`(-score, name)` 双键确定性排序；零分回退 `default=true`
  条目并在 trace 留痕。
- `tools/compose_mv_stage.py` 消费本清单组合 `Compose_<歌>.umap` 薄壳关卡
  （fx1/fx2 取不同条目）。
- 可选 DuckDB 资产索引 `drama_assets.duckdb` 默认也落本目录
  （`contract/drama_asset_catalog.py`）。

## 已核验（2026-11-29）
- fx 条目全部指向真实官方资产：`/Game/AnimationSample/Assets/VFX/`（Sparks2D/Lasers/Smoke/DustMotes/Electric/Steam）
- lighting/scenes/cameras 目前各只有 1 条 default 条目（MV_Stage 系自产舞台）
- 官方模板扩展方向：`/Game/Maps/MHC_LightingPresets_*`（MetaHuman 官方灯光预设）、
  `/Game/AnimationSample/Episodes/02_intro_beta/`（官方短片全流程模板）

## 约定
- 新增条目必须先在磁盘核实资产真实存在（路径格式 `/Game/<目录>/<资产名>`），
  禁止编造；moods 词表待补（当前全空，mood 维度打分实际为 0）

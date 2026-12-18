# s05_set — 场景阶段

## 职责
匹配与布置场景 / 舞台资产；复制/加载 MV_Stage；Blender 侧段工程搭建与摆场精调。

## 输入
- `suno_style.json` 的 `style_tags`
- 场景设定、资产库、`layout.json.stage_base`
- `dcc_blender.core` 的 `shots_breakdown.json` / `SHOTS` / `CHAR1` / `ENV_DIR`

## 输出
- `/Game/MV/Maps/` 下的舞台副本（官方基底只读）
- Blender 段工程 `SHOTS/<shot_id>/<shot_id>.blend`
- `Saved/MV/Log/<日期>/s05_set/set_modules.json`
- `Saved/MV/Log/<日期>/s05_set/naming_suggestions_<stage>.json`

## 子模块
| 文件 | 单一功能 |
|---|---|
| `steps.py` | D1 舞台场景 validate/inspect/correct/fix 四动作 |
| `build.py` | 复制官方舞台基底 / 加载 MV_Stage |
| `dcc_build.py` | Blender 逐段搭建工程、相机、previz 渲染 |
| `dcc_layout.py` | Blender 环境与角色对位、尺度归一、贴地修正 |
| `mv_04_set_standard.py` | lib/env 环境资产模块化审计（只读审计 + 米制修正） |
| `enforce_collections.py` | 03/04/05 阶段集合层级归位、命名建议输出 |
| `master_ui_guard.py` | 主文件 GUI 视口 check/fix 与可选精确基线 |

## 默认路径与覆盖
- `mv_04_set_standard.py`：`LIB_ENV=<工程>/Assets/mv/pro/lib/env`，`OUT_DIR=<工程>/Saved/MV/Log/<日期>/s05_set`；覆盖 `MV_S05_LIB_ENV` / `MV_S05_OUT_DIR` 或 `--lib-env` / `--out-dir`。
- `enforce_collections.py`：`WF=<工程>/Assets/mv/workflow`；覆盖 `MV_S05_WF_ROOT`、`--root`、`--stage`、`--out-dir`。
- `dcc_build.py` / `dcc_layout.py`：数据根由 `dcc_blender.core` 决定（`MV_DCC_ROOT` → `MV_PROJECT_DATA_ROOT` → 既有默认）。
- 主文件精确基线：`master_ui_guard.py --expected-objects` / `--expected-frame`，或 `MV_UI_EXPECTED_OBJECTS` / `MV_UI_EXPECTED_FRAME`；未提供时只做结构检查。

## 约束
- 只匹配不新建，缺资产换同义
- 不打光（s08）、不摆镜头（s09）；阶段之间不互相 import
- `dcc_build.py` 的 previz 三点光来自共享 `dcc_blender.lighting`，不引用 `s08_light`
- 不把审计/命名建议写进 `Assets/mv/workflow` 源目录
- 空输入、全跳过、单镜头失败、UI FAIL 均显式非零

## 验收
- [ ] 场景资产齐全，无漂浮/穿模
- [ ] 场景文件可被 s08 / s09 直接加载
- [ ] `python -m unittest discover -s Scripts/MV/pipelines/tests -t Scripts/MV` 通过
- [ ] `python Scripts/MV/pipelines/qa/verify_docs.py` 断链为 0
- [ ] `pwsh -File Scripts/MV/verify_mv_full.ps1 -Mode Offline` 的离线项 PASS（UE 项按环境 PENDING）

# workflow/_runner · 阶段步骤调度入口

按 validate/inspect/correct/fix 四动作调用各阶段 `steps.py`，报告落 `Saved/MV/Log/<date>/stages/`。

## 模块职责

集中调度：把命令行/环境变量参数翻译成对阶段 step 的四动作调用，并统一落报告。是唯一集中 import 各阶段 steps 的地方。

## 关键文件与入口

- `run_stage.py` — UE commandlet 入口；参数走环境变量 `MV_STAGE_ARGS`（JSON 数组），如 `["--list"]`、`["--step","D3","--action","validate"]`；集中 import 6 处 steps（s02/s04/s05/pipelines/s09/s11）后调 `core.dispatch()`。
- `core.py` — 兼容 shim，转发 `ue.stages.core`（四动作分发内核已迁出）。
- `ue_helpers.py` — 跨阶段共享 UE helper：`log`、`_Holder`、`_load_level`、`_use_scene_env`、`_run_chuying_import`、`_asset_pkg`、`_mesh_for_skeleton`、`_seq_anim_tracks`、`_seq_anim_skeleton`、`_char_comps`；常量 `CHAR_DIR`/`SEQ_DIR`/`PELVIS`。
- `__init__.py` — 仅 docstring。

## 依赖与边界

- `run_stage.py` import `unreal` + `workflow._runner.core` + 各阶段 steps（调度器 import 阶段是预期行为）。
- `ue_helpers.py` import `unreal` + `mv_report`；其中 `_run_chuying_import()` 运行时 import `workflow/s02_model/adapters/chuying/import_chuying_mv.py` —— 共享 helper 反向触达阶段适配器，属边界耦合点。
- **阶段之间不互相 import**；本目录是唯一集中 import 阶段 steps 的地方。

## 已知限制

- `core.py` 为过渡 shim，实现在 `ue/stages/core.py`。
- `ue_helpers.py` 放置规则：步骤函数体内调用的阶段数 ≥2 才放这里，仅 1 个阶段留在阶段 `steps.py`。

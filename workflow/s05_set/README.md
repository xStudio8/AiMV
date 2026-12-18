# workflow/s05_set · 场景资产

舞台地图复制/加载、Blender 段工程搭建与摆场精调、环境资产模块化审计、集合层级归位、主文件 GUI 视口检查。

## 模块职责

搭建舞台场景（复制/加载 MV_Stage）、在 Blender 侧逐段搭建工程与摆场精调、审计环境资产模块化、按角色归位集合、检查主文件 GUI 视口。

## 关键文件与入口

- `steps.py` — `@step("D1", "舞台场景", ..., scene="chuying")` → `d1_stage`，挂 validate/inspect/correct/fix；`fix()` 同进程跑 `import_chuying_mv.py` 重建场景。
- `build.py` — `@step("load MV_Stage")` → `_load_stage(cfg)`；`duplicate_stage(song_id)` 按 `layout.json.stage_base` 复制官方 Virtual Studio Kit 基底 → `layout.json.stage_map_path`（缺省 `scene("stage")`）；owner `setup_mv_project.py` + `mv_pipeline_sections_fill.py`。
- `dcc_build.py` — Blender 段工程搭建：`blender5.3 -b --factory-startup --python workflow/s05_set/dcc_build.py -- --shot <i>`；不带 `--shot` 时顺序处理全部镜头。
- `dcc_layout.py` — Blender 摆场精调：`blender5.3 -b --factory-startup --python workflow/s05_set/dcc_layout.py -- --shot <i>`；不带 `--shot` 时顺序处理全部镜头。
- `mv_04_set_standard.py` — Blender 5.3：`blender5.3 -b --factory-startup --python mv_04_set_standard.py [-- --lib-env <dir> --out-dir <dir>]`；环境资产模块化审计。
- `enforce_collections.py` — Blender 5.3：`blender5.3 -b --factory-startup --python enforce_collections.py [-- --root <dir> --stage 05_Set --out-dir <dir>]`；集合层级归位。
- `master_ui_guard.py` — Blender：`blender.exe -b <master.blend> --python master_ui_guard.py -- --check` / `-- --fix`；主文件 GUI 视口检查。

## 默认路径与覆盖

- `mv_04_set_standard.py`
  - `LIB_ENV = <工程>/Assets/mv/pro/lib/env`
  - `OUT_DIR = <工程>/Saved/MV/Log/<日期>/s05_set`
  - 覆盖：`MV_S05_LIB_ENV` / `MV_S05_OUT_DIR`，或 `--lib-env` / `--out-dir`
- `enforce_collections.py`
  - `WF = <工程>/Assets/mv/workflow`
  - 覆盖：`MV_S05_WF_ROOT`、`--root`、`--stage`、`--out-dir`
  - 命名建议写到 `OUT_DIR/naming_suggestions_<stage>.json`，不写源工程目录
- `dcc_build.py` / `dcc_layout.py`：`shots_breakdown.json`、`SHOTS`、`CHAR1`、`ENV_DIR` 由 `dcc_blender.core` 提供；`MV_DCC_ROOT` / `MV_PROJECT_DATA_ROOT` 覆盖语义不变。
- `master_ui_guard.py`：对象总数与当前帧默认不比较；精确基线用 `--expected-objects` / `--expected-frame` 或 `MV_UI_EXPECTED_OBJECTS` / `MV_UI_EXPECTED_FRAME`。

## 失败语义

- `mv_04`：`LIB_ENV` 缺失或没有有效 `.blend` → 非零，不写 `set_modules.json`；任一 `open_fail` / `unit_fix_error` / `asset_save_error` → 摘要含失败数，非零。
- `enforce_collections`：`WF` 缺失 → 非零；全部阶段跳过 → 非零；单阶段打开/保存/命名建议写盘失败 → 该阶段失败，最终非零。
- `dcc_build` / `dcc_layout`：plan 缺失、`shots` 为空、`--shot` 越界、Body 缺失、单镜头异常 → 汇总后非零。
- `master_ui_guard`：`--check` 任一检查失败 → 非零；`--fix` 修复后复检，最终仍失败 → 非零；未知参数 → 非零。
- 所有模块仅在 `__main__` 或显式调用时执行；导入不扫描资产、不保存文件。

## 依赖与边界

- `steps.py` import `unreal` + `workflow._runner.core/ue_helpers` + `ue.report`；`build.py` import `unreal` + `mv_common` + `mv_paths` + `workflow._runner.ue_helpers.log`；`dcc_build.py` import `bpy` / `mathutils` / `mv_dcc_core` / 共享 `dcc_blender.lighting`；`dcc_layout.py` import `bpy` / `mv_dcc_core`；`mv_04` / `enforce` import `contract.paths` + `bpy`；`master_ui_guard` import `bpy` / `mathutils`。
- 阶段之间不互相 import；previz 灯光使用共享 `dcc_blender.lighting`，不引用 `s08_light`。
- `s05` 只负责场景与阶段工程，不打最终光（s08）、不摆镜头（s09）、不渲染成片（s11）。

## 已知限制

- `build.py` docstring：「_spawn_actors / clear_character_bindings 未迁入（常量与 log 跨源），见 M2 报告」——缺失步骤。
- `dcc_build.py`：EEVEE 大场景原生崩溃故用 CYCLES；previz 只渲前 2 个机位。
- `mv_04_set_standard.py`：LOD 仅报告三角面数分布、不生成 LOD；唯一写回例外是米制 `scale_length` 修正 + `asset_mark`。
- `enforce_collections.py`：命名只出建议不重命名（防破坏 ARP rig/脚本依赖）；集合策略为角色/环境/装配三类。
- `master_ui_guard.py`：RENDERED 着色在 headless 保存时可能降级为 SOLID；Blender 运行时行为尚未在真实 `.blend` 上复验。

## 验证

```bash
python -m unittest discover -s Scripts/MV/pipelines/tests -t Scripts/MV
python Scripts/MV/pipelines/qa/verify_docs.py
pwsh -File Scripts/MV/verify_mv_full.ps1 -Mode Offline
```

# workflow/s02_model · 角色与道具建模

外部模型归一化（adapters）、MetaHuman 工具、角色预设写入、材质与衣柜构建。

## 模块职责

把各类来源的角色/道具模型导入 UE 并标准化（骨架、材质、Morph Target），为下游 Rig/动画阶段提供同骨架资产。

## 关键文件与入口

- `steps.py` — C1「FBX 导入标准化」/ C3「捏脸 Morph Target」两个 step，各含 validate/inspect/correct/fix，由 `_runner` 调度。
- `build.py` — UE 侧贴图/FBX 导入 helper（owner: `setup_mv_project.py`）；`MV_IMPORT_FBX=1` 才导入 FBX（默认跳过 62MB 文件）。
- `post_import_check.py` — VRM4U 重导入验证（顶层脚本，改 `MODEL_DIR` 后无头运行，结果写 `_post_import_check_out.txt`）。
- `export_wuwa_manny.py` — Blender 侧 WuWa Manny FBX 导出；`blender ... --python export_wuwa_manny.py -- [--source ...] [--out ...]`。
- 子目录：`adapters/`（mmd/cc5/humgen/chuying）、`metahuman/`、`character/`、`mpfb/`、`ue_material/`、`wardrobe/`。

## 依赖与边界

- `steps.py`/`build.py` import `unreal` + `workflow._runner.core/ue_helpers` + `mv_report`；`steps.py` 的 C3.fix 运行时 import 同阶段 `adapters/chuying/fix_chuying_morph.py`。
- **阶段之间不互相 import**；跨阶段装配放 `pipelines/`。

## 路径事实源与覆盖

- 工程根、`Assets/`、`Content/`、UE 可执行文件与 `.uproject` 来自 `contract/paths.py`（`PROJECT` / `ASSETS` / `CONTENT` / `UE_CMD` / `UPROJECT`）。
- 默认贴图目录：`Assets/mv/pro/lib/char/SourMiku/outfit_night`；`MV_TEX_SRC` / `MV_TEX_DIR` 可覆盖自动装配与材质工具。
- `run_pbr_check.py`：`MV_UE_CMD` / `MV_UPROJECT` / `MV_PBR_SCRIPT` / `MV_PBR_LOG`。
- WuWa 导出：`MV_WUWA_SOURCE` / `MV_WUWA_OUT`；Chuying：`MV_CHUYING_TEXTURE_DIR` / `MV_CHUYING_SEQ`。
- `post_import_check.py` 通过 `unreal.Paths.project_content_dir()` 定位 Content，不再拼接工程绝对路径。

## 已知限制

- `steps.py` 注释记录旧实现缺陷已修：C1.correct 旧设 `override_materials=None` 在 UE5.8 抛 TypeError 却假 PASS；C1.fix 旧为空操作却报 rebound。
- `export_wuwa_manny.py` 的 manifest 标 `roll_aligned=False`（骨 roll 未对齐 UE Manny，挂同名 Skeleton 异常时需先跑 roll 对齐）。
- `build.py` 仍有 LanYing 默认资产路径（仅 `MV_IMPORT_FBX=1` 时走 FBX 导入），未纳入本轮路径改造。
- 各子目录多数无 `steps.py` / `__init__.py`（非独立阶段包）。

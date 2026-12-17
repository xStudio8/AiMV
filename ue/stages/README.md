# ue/stages · 阶段注册表与调度内核

## 模块职责
12 个阶段的契约注册表（单一事实源）与 UE 阶段步骤的调度内核：`registry.py` 定义阶段元数据、alias 与路径门禁，`core.py` 提供步骤注册、参数解析与四动作分发。

## 关键文件/入口
- `registry.py` — `STAGES`（12 条契约）/ `ALIASES` / `KERNEL_MODULES` / `PUBLIC_ENTRIES` / `check()` / `summary()` / `main()`：阶段 id、状态、实现路径的校验；`--list` / `--check [--strict] [--json]`。
- `core.py` — `step()` 装饰器 / `dispatch()` / `_parse_args()` / `_run_all()` / `run_action()`：每步 correct/fix/validate/inspect 四动作分发，verdict 落 mv-report；参数优先取环境变量 `MV_STAGE_ARGS`。
- `__init__.py` — 从 `registry.py` 通配导出，兼容 `import workflow` shim。

## 依赖与边界
- `registry.py` 只读、纯 Python（不 import `unreal`），可被 `verify_mv_pipeline.py`、根入口与 qa/ 调用。
- `core.py` 依赖 `unreal` 与 `ue.log` / `ue.report` / `contract.paths`；由 `workflow/_runner/run_stage.py` 驱动，不直接被业务阶段 import。
- 阶段之间不互相 import；跨阶段编排放 `pipelines/`，本目录只放注册表与调度原语（AGENTS.md 阶段包规则）。

## 命令/用法
- 列阶段：`python ue\stages\registry.py --list`（或 `python -m ue.stages.registry --check`）。
- 契约门禁：`python ue\stages\registry.py --check [--strict] [--json]`（有 FAIL 退出 1）。
- 步骤执行：`UnrealEditor-Cmd.exe <proj> -run=pythonscript -script=Scripts/MV/workflow/_runner/run_stage.py -- --list` / `-- --step C2 --action validate`（见 `core.py` docstring）。

## 已知限制
- `core.py` 的 UE commandlet 不转发 `--` 后参数，必须改用 `MV_STAGE_ARGS`（JSON 数组）传参。
- `registry.check()` 的 `--strict` 会把根目录散落脚本与缺 `steps.py` 的 active/thin 阶段升级为 FAIL。

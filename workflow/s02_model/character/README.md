# workflow/s02_model/character · 角色预设 UE 侧执行

按 `config/character_presets/` 的 JSON 在 commandlet 写 Mutable 参数并落报告。

## 模块职责

读 `config/character_presets/<song>.json`，对 CO 实例逐条写 Mutable 参数并回读验证，落 mv-report/v1；不生成动画、不碰渲染。

## 关键文件与入口

- `apply_preset_headless.py` — 无位置参数；读 env `MV_SONG` / `MV_DRY` / `MV_CO_INSTANCE`，或 `--song`（必填）/ `--dry` / `--co-instance`；缺 song 时 `SystemExit("MV_SONG or --song is required")`。

## 依赖与边界

- `from contract.character_preset import load_character_preset` + `from ue.report import write_report` + `import unreal`；用 `contract/` 与 `ue/` 共享层。
- **阶段之间不互相 import**；无 `steps.py` / `__init__.py`。

## 已知限制

- commandlet 的 `-run=pythonscript` 不转发自定义 argv，优先读环境变量。
- 仅支持 10 种参数类型（`SETTERS`/`GETTERS` 表），未知类型记 problem。

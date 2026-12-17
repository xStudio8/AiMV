# dcc_blender · Blender 侧桥接层

## 模块职责
Blender 侧实现与 Blender→UE handoff 产出：共享 DCC 内核原语（分段子进程、link 加载、求值帧映射、灯光色板、三点光、备份）与把导出结果收成校验过的 manifest。不 import `unreal`，与 `ue/` 严格分侧。

## 关键文件/入口
- `core.py` — `load_plan()` / `pick_action()` / `light_palette()` / `load_linked()` / `eval_frame()` / `iter_fcurves()` / `run_per_shot()` / `backup_bak()`：各阶段 `dcc_*.py` 共享的 Blender 内核；常量 `BLENDER` / `FPS` / `LIGHT_PALETTE` / `ENERGY_ACTION`。
- `lighting.py` — `add_three_point()` / `add_three_point_group()` / `brighten_materials()`：Blender 三点光与材质提亮共享原语，供 s05 previz 与 s08 兼容层调用。
- `write_handoff.py` — `write_handoff(path, mesh_asset, mesh_fbx, ...)`：收集 FBX/贴图路径，构造 `HandoffModel` 并落 manifest；不 import `bpy`，路径由调用方传入。
- `send2unreal/push_auto.ps1` — Blender send2ue 无头自动推送角色到 UE 的包装器，并验证 `.uasset` 落盘；`send2unreal/push_auto.py` 为 Blender 内执行脚本。
- `__init__.py` — 包标记。

## 依赖与边界
- 允许被 workflow/ 各阶段的 `dcc_*.py`（经根 shim `mv_dcc_core.py`）与 pipelines/ 调用；`write_handoff()` 由 Blender 侧导出脚本调用。
- **不得** import `unreal`，不得启动 UE commandlet；两侧共享的数据放 `contract/`（AGENTS.md 依赖规则 2）。
- `core.py` 的 `bpy` 只在函数体内 import（`load_linked()`），模块导入期不依赖 Blender 环境。

## 命令/用法
- 阶段脚本经根 shim 引用：`import mv_dcc_core`（shim 再转 `dcc_blender.core`），见 `core.py` 模块 docstring。
- 本目录无独立 CLI；`write_handoff()` 由 Blender 侧导出脚本直接调用。

## 已知限制
- `core.py` 数据根支持 `MV_DCC_ROOT` / `MV_PROJECT_DATA_ROOT` 覆盖；两者都未设置时仍回退到历史布局 `D:\Assets\mv`。`BLENDER` 支持 `MV_BLENDER_EXE`，未设置时回退到 `F:\tool\art\Blender5.3\blender.exe`。换机前应显式设置这两个环境变量。
- `run_per_shot()` 每段起独立 Blender 进程（内存隔离防 OOM），单段超时默认 280s。

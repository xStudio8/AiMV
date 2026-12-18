# workflow/s08_light · 灯光

UE 侧段落灯光/三点布光，Blender 侧标准三点光 Key/Fill/Rim + 材质提亮，以及全阶段（00~09）三点光重渲样张。

## 模块职责

按段落写入灯光与后处理，提供 Blender 侧标准三点光模块与全阶段重渲样张工具。

## 关键文件与入口

- `build.py` — `apply_light(sec)` / `@step("setup lighting & post process") setup_lighting(cfg)`；owner `mv_pipeline_sections_fill.py` + `mv_pipeline_ue.py`；无 `__main__`。
- `three_point_light.py` — 兼容层：转发 `dcc_blender.lighting` 的 `add_three_point()` / `add_three_point_group()` / `brighten_materials()`；实现与样张入口已不在本文件。
- `relight_all_stages.py` — 模块级直接 `main()`；Blender 5.3 无头（`--factory-startup` 必须）；无显式命令行字符串。

## 依赖与边界

- `build.py` import `unreal` + `from mv_common import get_world, log, step`；`three_point_light.py` 只转发共享 `dcc_blender.lighting`；`relight_all_stages.py` 用 bpy + 同包 `from three_point_light import add_three_point, brighten_materials`。
- 无 `steps.py`（active 阶段却未注册到 `workflow/_runner/run_stage.py`）；不 import 其他 sNN。
- 三点光实现已上提到 `tools/dcc_blender/lighting.py`，s05 等阶段直接引用共享原语；`three_point_light.py` 仅为历史路径兼容。

## 已知限制

- `relight_all_stages.py`：08_Comp 跳过布光只重渲、EEVEE 黑帧回退 CYCLES×1.8、comp_scene 无相机需兜底。
- `build.py`：场景无 DirectionalLight，段落灯光作用于 `MV_KeyLight`，各段以最后一段为准。

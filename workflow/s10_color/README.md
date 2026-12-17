# workflow/s10_color · 色彩管理（thin）

UE PostProcess 的**调色部分**归本阶段；渲染效果（bloom/DOF/模糊/AO/SSR）归 s11_render。

## 模块职责

按 `sections.json` 的 `light`（cold/neutral/warm）选出全片主调，产出颜色参数档（不建模、不写渲染设置）。

## 关键文件与入口

- `colorist.py` — `python Scripts/MV/workflow/s10_color/colorist.py`；读 `sections.json`，产出 `Saved/MV/color_grade.json`。
- `__init__.py` — 阶段声明。

## 输出契约

`Saved/MV/color_grade.json`（schema `mv-color-grade/v1`）的 `settings` 段是 UE PostProcessSettings 属性表：
`white_temp` / `white_tint` / `color_saturation` / `color_contrast` / `color_gain` / `scene_color_tint` / `film_slope`。

## 依赖与边界

- 只 import `contract/`；不 import `unreal`，不 import 其他 sNN 阶段。
- 不写 UE 资产，不写 PostProcessVolume —— 由 s11 的 S11-2 统一写入。

## 已知限制

- 全片只有一个主调档；逐段调色需主序列挂 PostProcess 轨后才成立。
- 曝光/EV 由 s08_light 的灯光预设独占，本阶段不碰，避免同属性互相覆盖。

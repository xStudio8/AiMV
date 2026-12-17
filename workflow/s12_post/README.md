# workflow/s12_post · 后期（planned）

预留目录，待接入。

## 模块职责

后期阶段占位；状态 planned，待吸收 `Content/Python/mv_render_executor.py`（AGENTS.md 记「放在 M3 之后单独做」）。

## 关键文件与入口

- `__init__.py` — 仅 docstring：`阶段 s12_post: 后期（契约见 ue/stages/registry.py STAGES）`。无 CLI、无 `steps.py`。

## 依赖与边界

- 无任何 import；不 import 其他 sNN 阶段。
- 边界（2026-11-27）：UE 内置 PostProcess 属渲染管线内部设置，**不在本阶段** —— 调色（Color Grading / LUT / Tonemapper）归 `s10_color`，Bloom / DOF / Motion Blur / AO / SSR 归 `s11_render`，且必须在按帧渲染之前写入并保存关卡。
- **阶段之间不互相 import**。

## 已知限制

- planned 占位；缺 `steps.py`；待吸收 `mv_render_executor.py`。

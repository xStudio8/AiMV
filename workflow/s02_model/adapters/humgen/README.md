# workflow/s02_model/adapters/humgen · HumGen3D 适配器

无头生成亚洲角色资产（备用路线，主线已切 CC5）。

## 模块职责

用 HumGen3D 插件在 Blender 无头生成/验证角色，作为 CC5 之外的备用角色来源。

## 关键文件与入口

- `generate_humgen_roles.py` — Blender：`blender.exe -b --python Scripts/MV/workflow/s02_model/adapters/humgen/generate_humgen_roles.py -- --role HG_Asian_M_Ben`；`--probe` 探测、`--verify` 验证、`--no-pack` 跳过打包；4 个 role key。

## 依赖与边界

- import `bpy` + 运行时 `from HumGen3D import Human`；其余纯 stdlib；无 `ue/`、无其他 sNN 阶段 import。
- **阶段之间不互相 import**；无 `steps.py` / `__init__.py`。

## 已知限制

- 备用路线，主线已切 CC5。
- `from_preset` 必须 `prettify_eevee=False`；不调用 modal/invoke/context.area operator；保存用 `relative_remap=False` + `pack_all()`。
- 单角色单进程（避免 HG 全局状态串味）。

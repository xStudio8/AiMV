# workflow/s02_model/adapters · 模型来源适配器集合

每类外部模型一种格式归一化路径，上层阶段不感知具体来源。

## 模块职责

把 MMD / CC5 / CHUYING / HumGen 四类外部模型各自归一化成 UE 可消费的资产（FBX + 骨架 + 材质 + 动画），供 s02_model 阶段统一使用。

## 关键文件与入口

- `mmd/` — PMX/VMD 优化、Blender 导出、UE FBX 导入、VRM4U 自动导入（现役主线）。
- `cc5/` — 外部 FBX 进 CC → AccuRIG → 统一导出 → UE 导入的归一化实现。
- `chuying/` — 初音/古风工程拆分、服装/材质/表情修复、FBX/ABC 导出与 UE 导入。
- `humgen/` — HumGen3D 角色生成（备用路线，主线已切 CC5）。
- 无顶层 .py、无入口；无 `__init__.py`。

## 依赖与边界

- 各适配器独立，分别 import `bpy`（Blender 侧）或 `unreal`（UE 侧）+ `mv_log`/`mv_report`/`fbx_contract` 等共享层。
- **阶段之间不互相 import**；被 `workflow/s02_model/steps.py` 与 `workflow/_runner/ue_helpers.py` 反向引用（同阶段内）。

## 已知限制

- 适配器不是独立阶段包，无 `steps.py` / `__init__.py`。
- 各适配器路径多硬编码 D:/I: 盘，且部分脚本模块级直接执行（无 `__main__` 守卫）。

# workflow/s02_model/ue_material · UE 材质工具

PBR 检查、PBR/NPR 母材质模板与 MIC、Mutable 参考复制、动画探查材质。

## 模块职责

UE 侧材质工具集：GeometryCache 材质槽检查、PBR/NPR 母材质模板 + MIC 实例体系、贴图扫描自动指派、Mutable 参考资产复制、_AnimProbe2 白模→贴图材质重建。

## 关键文件与入口

- `run_pbr_check.py` — `python run_pbr_check.py`；subprocess 调 UE commandlet 跑 `ue_pbr_check.py`（`timeout=280`），仅 `__main__` 执行。路径用 `MV_UE_CMD` / `MV_UPROJECT` / `MV_PBR_SCRIPT` / `MV_PBR_LOG` 覆盖。
- `ue_char_pbr_build.py` — PBR 角色母材质系统建库：6 MF + MPC + 5 母材质 + 3 Preset + 2 SSP；幂等，`PBR_FORCE=1` 就地重建。
- `ue_mi_batch.py` — T7 批量 MI：`PBR_MODE=dump|build`，只读 Paragon 源 MI，产物落 `/Game/Materials/Instances/<角色>/`，已存在跳过。
- `ue_lookdev_build.py` — T8 验收关卡：建 `/Game/Maps/LV_Character_Lookdev`，Paragon 原材质 vs 新 PBR 并排 + 统一光照，重复执行重建。
- `ue_npr_fix.py` — T9 低风险整改：修 `lanruo_MB` 灰白模槽、`SourMiku_Model` 双套收口到 `MI_SourMiku-*`；改前备份网格到 `Saved/MV/_Bak/NPRFix_<时间戳>/`，幂等。
- `ue_pbr_check.py` / `ue_material_templates.py` / `ue_animprobe_materials.py` / `pbr_loader.py` — 编辑器内 `exec(open(...).read())` 执行；分别做 GeometryCache 材质槽检查、母材质×2 + MIC 体系、ABC 白模→贴图材质重建、贴图扫描→MIC→指派。
- `copy_mutable_ref.py` — 无 CLI；顶层 `shutil.copy2` 一次性拷贝 MutableSample 参考资产。

## 依赖与边界

- 材质装配脚本 `ue_animprobe_materials.py` / `pbr_loader.py` / `ue_material_templates.py` 用 `try: import unreal`（非 UE 环境 dry_run）；`ue_npr_fix.py` 的 `CONTENT` / `BAK` / `LOG` 也从 `contract.paths` 派生。
- `run_pbr_check.py` 只依赖 `contract.paths` + `subprocess`，不 import `unreal` / `bpy`；`copy_mutable_ref.py` 仅 os/shutil。
- 无 sNN、无 `ue/` 包；**阶段之间不互相 import**；无 `steps.py` / `__init__.py`。

## 已知限制

- `pbr_loader.py` 缺母材质时 `sys.exit(1)`（须先跑 `ue_material_templates.py`）。
- `ue_material_templates.py` 的 `classify()` 仍按 SourMiku 前缀/关键字分类；`TEX_DIR` 可从 `ASSETS` 推导并被 `MV_TEX_DIR` 覆盖。
- `run_pbr_check.py` 的 UE commandlet 超时上限 280s；注释「UE 命令行 pythonscript 已三次实证卡顿/超时」仍成立。

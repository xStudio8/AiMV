# XCC_Standard · XCC 换装标准化 PoC / Real 双链

XCC 参考骨架标准化的两条链：PoC（官方 DT_Standard 换装数据表练习）与
Real（真模 MMD FBX → XCC 槽位结构标准化）。`xcc_paths.py` 是三运行时
（UE/Blender/PS）路径解析的单一事实源。

## 链路
- **PoC**：`run_poc.ps1`（编排）→ `xcc_step1_reference.py`（UE：导出共享骨架参考 FBX + DT_Standard→JSON）→ `xcc_step2_blender.py`（Blender 无头：参考 FBX → 双槽 FBX + 交换清单）→ `xcc_step3_import.py`（UE：导回 FBX 并克隆 DT_Standard 行注册 wardrobe DataTable）→ `xcc_validate.py`（权威校验：骨架/RowName 唯一/复合表/UI 暴露）
- **Real**：`xcc_real_standardize.py`（Blender 无头：MMD FBX → XCC 槽位结构标准化）——**仅结构有效、非最终蒙皮**（`FBX_UE_READY = False`，禁止直接进 UE；Final Outfit 权重/retarget 留人工）
- `xcc_cleanup.py` — PoC 回滚（默认 dry-run，需 `XCC_CLEANUP_CONFIRM=1`）

## 目录
- `PoC_Out/`、`Real_Out/`、`Reference/` — 链产物（JSON 报告/FBX）与参考 FBX（历史证据，不删）

## 注意
- `xcc_step2_blender.py`、`xcc_real_standardize.py` import `bpy`，是 ue/ 目录
  "不 import bpy" 约定的**显式豁免**（自包含子管线，不 import ue 内其他模块）
- FBX 契约事实源从 `__file__` 上溯找 `MV/workflow`（兼容历史 `Assets/mv/workflow`），与 contract/ 单一事实源
  并行（第二事实源，改动需同步）
- Real 链只有半截：UE 侧导入/校验脚本（step3 只对 PoC_Out）尚未实现

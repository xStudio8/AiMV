# workflow/s02_model/adapters/chuying · CHUYING 适配器

初音/古风（CHUYING）工程拆分、服装/材质/表情修复、FBX/ABC 导出与 UE 导入。

## 模块职责

把 CHUYING 的 Blender 工程拆成模块资产库，修复材质/表情，导出 FBX/ABC 与镜头/灯光/音频时间轴，再由 UE 侧一键导入并修复 Morph Target 与 PBR 材质。

## 关键文件与入口

UE commandlet（均 `-run=pythonscript -script="Scripts/MV/workflow/s02_model/adapters/chuying/<file>" -nullrhi -unattended -nopause`）：

- `import_chuying_mv.py` — 一键导入；env `CHUYING_ANIM`(full|10s|skip) / `CHUYING_AXIS`(flipy|rot270|rot0|rot90|rot180) / `CHUYING_KEY_STRIDE` / `CHUYING_LOOKAT` / `CHUYING_AUX` / `CHUYING_FORCE` / `CHUYING_MAP` / `CHUYING_DRY`；报告 `ChuyingImport_result.txt`。
- `fix_chuying_morph.py` — Morph Target 修复；env `CHUYING_MORPH_APPLY` / `MV_MORPH_DIR` / `CHUYING_MORPH_MAP`；提供 `run()` 供 `workflow/s02_model/steps.py` C3.fix 同进程调用；报告 `ChuyingMorph_result.txt`。
- `fix_chuying_materials.py` — PBR 材质修复；env `CHUYING_SHADING`(pbr|unlit) / `CHUYING_MAT_MODE`(override|asset) / `CHUYING_PBR_FILL` / `CHUYING_EXPOSURE_BIAS`；报告 `ChuyingMaterialFix_result.txt`。

Blender（`blender.exe -b <blend> --python <file>`）：

- `apply_chuying_outfit.py` — 换装贴图固化；env `MV_OUTFIT_PRESET`(night|sakura|mint)。
- `preview_chuying_colors.py` — 配色预览；env `MV_COLOR_FRAME` / `MV_COLOR_PERCENT` / `MV_COLOR_OUT`。
- `export_chuying_fbx.py` — 模型/舞蹈 FBX 导出；`-- [--full] [--dry-run]` + `--outdir`/`--frame-*`/`--all-bones`/`--facial`/`--simplify`/`--no-embed`/`--force`。
- `export_chuying_materials.py` — 材质→贴图映射导出。
- `export_chuying_timeline.py` — 镜头/灯光/音频时间轴导出；`-- [--sample-step 15] [--dry-run]`。
- `export_abc_cache.py` — ABC 缓存导出（路径硬编码）。
- `split_chuying_modules.py` — 工程拆模块资产库；env `MV_MODULE`(role|camera|light|env|master) / `MV_SPLIT_SRC`。

## 依赖与边界

- UE 侧 import `unreal` + `mv_log.report_path` + `mv_paths.scene`；Blender 侧 import `bpy`（`export_chuying_fbx.py` 另 import `fbx_contract`/`rig.export_isolation`/`mv_report`；`apply_chuying_outfit.py` 需 numpy）。
- **阶段之间不互相 import**；反向被 `workflow/s02_model/steps.py` 与 `workflow/_runner/ue_helpers.py` 引用（同阶段内）。

## 已知限制

- UE5.8 FBX 不产 Morph Target；MikuMikuToon/Bloom/投影阴影需 UE 另做；GN 头发/Wiggle2/Alembic 布料不随 FBX；镜头为采样+插值近似；不要写 Interchange CDO（EXIT=3）。
- `fix_chuying_morph.py`：morph 只在全新导入时创建，覆写旧资产会静默丢；默认只校验，`CHUYING_MORPH_APPLY=1` 才迁移。
- `fix_chuying_materials.py`：GUI 占用资产时 SavePackage 静默失败（Error Code 32），asset 模式需先关编辑器。
- `export_chuying_timeline.py` 输出 JSON 含 `limitations` 列表；`export_chuying_fbx.py` 的 `--facial` 仅供参考。

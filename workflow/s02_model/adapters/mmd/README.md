# workflow/s02_model/adapters/mmd · MMD 适配器

PMX/VMD 优化、Blender 导出、UE FBX 导入与 VRM4U 自动导入。

## 模块职责

把 MMD 素材（PMX 模型 + VMD 舞蹈/表情/相机）在 Blender 矫正后导出 FBX + 清单，再由 UE 侧成套导入；同时提供 VRM4U 自动导入与场景模块 Apply Scale 烘焙。

## 关键文件与入口

- `import_mmd_fbx.py` — UE commandlet：`UnrealEditor-Cmd.exe VirtualStudio.uproject -run=pythonscript -script="Scripts/MV/workflow/s02_model/adapters/mmd/import_mmd_fbx.py" -nullrhi -unattended -nopause`；env `MMD_FBX_MODEL` / `MMD_FBX_SKELETON`(new|reuse) / `MMD_FBX_SKIP_ANIM` / `MMD_FBX_CLEAN` / `MMD_FBX_FACIAL`；报告 `MMDFBXImport_result.txt`。
- `export_mmd_from_blender.py` — Blender 无头导出：`blender.exe -b <mmd.blend> --python ... -- --outdir <dir>`；选项 `--dry-run`/`--force`/`--frame-end`/`--bone-action`/`--facial-action`/`--skip-pmx`/`--skip-vmd`/`--skip-fbx`/`--fbx-*`；一个模型一个文件夹 + `ue_import_manifest.json`。
- `optimize_pmx.py` — Blender PMX 优化：`blender.exe -b <mmd.blend> --python ... -- --dry-run`；选项 `--geometry`/`--materials`/`--textures`/`--physics`/`--merge-dist`/`--save`/`--save-as`。
- `import_vrm4u_auto.py` — UE 顶层脚本；env `VRM_SRC`/`VRM_DEST`/`VRM_OUT`；输出 `_vrm4u_auto_out.txt`。
- `bake_apply_scale.py` — Blender 场景模块 Apply Scale 烘焙；`blender5.3 -b --factory-startup --python bake_apply_scale.py`。

## 依赖与边界

- UE 侧 import `unreal` + `mv_log.report_path`；Blender 侧 import `bpy` + `mv_log.report_path`；`export_mmd_from_blender.py` 另 import `fbx_contract` / `rig.export_isolation` / `mv_report`。
- **阶段之间不互相 import**。

## 已知限制

- FBX 有 47 个 shape keys 但 UE5.8 Interchange/legacy 均产出 0 个 Morph Target。
- commandlet 里改 `InterchangeGenericMeshPipeline` CDO 会触发 `AnimSequenceHelpers.cpp` 断言崩溃（EXIT=3）。
- reuse 511 骨标准骨架会因 543 骨合并失败，默认新建 Skeleton。
- `export_mmd_from_blender.py` 失败不落 manifest，但残留的旧 manifest 不会被删除/覆盖，需人工核对。
- `bake_apply_scale.py` 实为 04_Anim/05_Set 场景模块任务，路径硬编码 D: 盘。

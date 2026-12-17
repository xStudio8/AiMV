# workflow/s02_model/adapters/cc5 · CC5 适配器

外部 FBX 进 CC → AccuRIG → 统一导出 → UE 导入的归一化实现。

## 模块职责

把外部模型 FBX 导入 Character Creator 5，归一化骨架/材质/表情后导出，供 UE 侧成套导入。

## 关键文件与入口

- `import_cc5_character.py` — Blender：`blender.exe -b --python Scripts/MV/workflow/s02_model/adapters/cc5/import_cc5_character.py -- --probe`；`-- --fbx <路径> [--name Fritia]`；`blender.exe -b <产物.blend> --python ... -- --verify`；参数 `--with-anim` / `--no-pack`。
- `standardize_external_model.py` — Blender：`blender -b -noaudio --factory-startup --python standardize_external_model.py -- --model <外部模型.fbx> [--stage 01_Model] [--out-dir <dir>]`；参数 `--template`。

## 依赖与边界

- `import_cc5_character.py` 仅 `bpy` + stdlib；`standardize_external_model.py` import `bpy` + `mv_report`（`sys.path` 插入 `Scripts/MV`）。
- 无 `ue/`、无其他 sNN 阶段 import；**阶段之间不互相 import**；无 `steps.py` / `__init__.py`。

## 已知限制

- `import_cc5_character.py` 依赖插件 `cc_blender_tools-2_4_4` 与 `bpy.ops.cc3.importer`；缺同名 `.json` 时材质/表情重建不完整（仅 WARN）；路径硬编码 `I:\3D\Reallusion\...`。
- `standardize_external_model.py` 只支持 fbx/obj；缺贴图记 WARN 不 FAIL；报告写死到 `02_Rig/_rigcheck/`；路径硬编码 `D:\Project\VirtualStudio`。

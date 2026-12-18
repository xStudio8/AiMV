# s02_model — 角色与道具建模

## 职责
把外部/引擎角色模型归一化到 UE 资产（骨架、网格、材质、Morph Target），并提供 MetaHuman、材质模板、换装与衣柜工具；生产装配由 `_runner` 或 `pipelines/` 编排。

## 当前实现（以磁盘为准）
| 路径 | 功能 |
|---|---|
| `steps.py` | C1「FBX 导入标准化」、C3「捏脸 Morph Target」四动作（validate/inspect/correct/fix），由 `_runner` 调度 |
| `build.py` | UE 侧贴图/FBX 导入 helper（owner: `setup_mv_project.py`）；`MV_IMPORT_FBX=1` 才导入 FBX |
| `post_import_check.py` | VRM4U 重导入验证；改 `MODEL_DIR` 后无头运行，结果写 `_post_import_check_out.txt` |
| `export_wuwa_manny.py` | Blender 侧 WuWa Manny FBX 导出；`blender ... --python export_wuwa_manny.py -- [--source ...] [--out ...]` |
| `adapters/` | `mmd` / `cc5` / `humgen` / `chuying` 外部模型导入与归一化 |
| `metahuman/` | MetaHuman 加载/捏脸/换装验证、`avatar_pipeline.py`、`auto_character_setup.py` 材质自动装配 |
| `character/` | 角色预设应用（`apply_preset_headless.py`） |
| `mpfb/` | MPFB 2 角色/制衣备选 PoC，不接主流 FBX/UE 链 |
| `ue_material/` | PBR/NPR 材质检查、母材质模板与 MIC、白模→贴图材质重建 |
| `wardrobe/` | 衣柜构建、导出、切换 |

## 路径约定
- 工程根、`Assets/`、`Content/`、UE 可执行文件与 `.uproject` 统一来自 `Scripts/MV/contract/paths.py`：`PROJECT` / `ASSETS` / `CONTENT` / `UE_CMD` / `UPROJECT`。
- s02 默认贴图资产是 `Assets/mv/pro/lib/char/SourMiku/outfit_night`；可用 `MV_TEX_SRC` 或 `MV_TEX_DIR` 覆盖。
- UE 资产仍用 `/Game/...` 原样引用；磁盘路径从 `contract.paths` 推导，不写死 `D:\Project\VirtualStudio`。
- WuWa 导出默认用 `ASSETS` + `MV_WUWA_SOURCE` / `MV_WUWA_OUT`；Chuying 用 `MV_CHUYING_TEXTURE_DIR` / `MV_CHUYING_SEQ`。
- PBR 驱动用 `MV_UE_CMD` / `MV_UPROJECT` / `MV_PBR_SCRIPT` / `MV_PBR_LOG`；空环境变量按未设置处理。

## 执行顺序
外部模型归一化 → FBX/贴图导入 → 材质与骨架检查 → 捏脸/换装 → 导出锁定资产包 → s03 Rig。

## 约束
- 阶段之间不互相 import；s02 内可 import `contract/` 与 `workflow/_runner`。
- UE/Blender 脚本必须能在非 UE/非 Blender 环境通过语法检查（`try: import unreal` + dry_run，或静态测试）。
- 缺资产显式失败，不静默回退到旧机器路径。
- 生产阶段优先匹配/调整已有资产；MPFB 只是并列备选 PoC。
- 换装后需人工预览确认（闸门）。

## 验收
- 规范测试：`python -m unittest discover -s Scripts/MV/pipelines/tests -t Scripts/MV`。
- 文档审计：`python Scripts/MV/pipelines/qa/verify_docs.py`。
- UE/Blender 侧人工验收：角色外观符合设定、无穿模，资产清单完整，s03 可直接读取。

# qa

## 模块职责

只读验收与门禁：UE 资产 / 多歌曲校验、模型骨架与形变验收、Blender 工程 / 标准化 / 交付标准审计、换装与预设 API 探针。不写业务资产，报告落 `Saved/MV/Log/<date>/`。

## 关键文件与入口

按运行面分组：

- **UE commandlet**（`import unreal`）：`verify_ue_assets.py`（端到端 UE 资产校验：素材/动画、时序编排、渲染；`MVPipe_UEAssets_result_*.txt`，FAIL 非零退出）、`verify_multi_song_assets.py`（逐首歌 sections.json / 音乐 / 模型 / Master / SEC_* 校验）、`verify_gasp_retarget.py`（GASP 重定向产物骨架/时长）、`verify_chuying_mv.py`（《最初的声音》UE 复刻只读校验）、`handoff_verify.py`（Blender→UE FirstSound 交接链）、`probe_preset_api.py`（换装 API 在 commandlet / 编辑器两面的可达性探针）。
- **Blender `-b`**（`import bpy`）：`verify_manny_deform.py`（真实 GASP 动画注入形变验收 + 负例）、`verify_all_stages.py`（00~09 双角色导入渲样张）、`verify_mv_posture.py`（几何级直立 / 在动判定）、`verify_standardization.py`（异构模型标准化工作流验证）、`rig_validation.py`（Rig 五类检查 + 验证场景）、`rigcheck_import.py`（以 ue5rig 标准 Manny 为参照导入对照）、`collect_model_registry.py`（采集模型注册表证据）、`audit_standard.py` / `delivery_standard.py` / `align_delivery_official.py`（规范 / 交付标准审计与矫正）、`inspect_blend_project.py` / `inspect_ue5rig.py`（只读探查）、`validate_divine_cut_fit.py` / `diagnose_divine_cut_state.py`（Divine Cut 换装只读验证 / 诊断）。
- **宿主 Python**（纯 stdlib）：`verify_standards.py`（官方标准配置门禁：`contract/standards/*.json` 逐项比对 Blender/UE/Rig/阶段源码字面量，落 `mv-report/v1`，FAIL 非零退出）、`verify_all_models_manny.py`（静态门禁：骨架前置条件，非形变验收）、`verify_iteration.py`（Spec-Kit 迭代审计：`.specify/specs` 编号/状态/任务/证据 + `feature.json` 指针，`mv-iteration-audit/v1`，FAIL 非零退出）、`check_pipeline.py` / `e2e_check.py`（全链 / E2E 健康检查，读 `shots_breakdown.json`）。
- `_verify_common.py` — 两个 UE 资产 verifier 共用的 `p`/`chk`/`safe` 辅助（`make_helpers` 工厂注入 verdict 回调与列宽）。
- `asset_audit/` — 内容级资产审计专项，见其 README。

## 依赖与边界

只读，不写业务资产（`align_delivery_official.py` 例外：会矫正 `.blend` 的视图变换 / 输出格式，需显式运行）。可 import `contract/`、`mv_common`/`mv_paths`/`mv_sections`、`mv_report`/`mv_log`、`ue/`。报告统一 `mv-report/v1` envelope 或文本，落 `Saved/MV/Log/<date>/`。

## 已知限制

- 部分存量脚本仍硬编码 `D:\Project\VirtualStudio` 或历史 `D:\Assets\mv` 路径与歌曲名。
- `verify_all_models_manny.py` 是可证伪静态门禁，不冒充形变验收；真实形变由 `verify_manny_deform.py` 做，UE 侧重导需内存 ≥16GB 并按 `MANUAL_RERUN.md`。
- `verify_mv_posture.py` 不依赖图片读取（本环境 PNG 不可读），纯几何数值证据。
- 静态验收 `verify_mv_pipeline.py` 基线为 `FAIL=1 WARN=2`（非 PASS）。

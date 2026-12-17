# qa/asset_audit

## 模块职责

资产审计专项（asset-audit/v1）：对 `Content` 下 `.uasset` / `.umap` 做内容级真值重扫，分类 active / shell / legacy / not_landed / residue，核实脚本与资产是否落地。只读不改文件（禁删约定）。

## 关键文件与入口

- `uasset_probe.py` — 共享字节探针（纯 stdlib）：`os.walk` + `open('rb')` 现场重算，magic `C1832A9E`、前 24 字节 `<6i` 头整数、ASCII / UTF-16LE 双相位字符串扫描；不解析包结构、不改文件。
- `verify_character_assets.py` — CharacterAssetAudit：角色资产必检项 + Rig/MMD 目录 + 陈旧阈值，报告 `CharacterAssetAudit_result.{txt,json}`。
- `verify_mv_assets.py` — MVAssetAudit：现场重扫 `Content/MV` 与 `Content/UDE`，读 `.wav` 头 / 配置 JSON 重算；硬缺陷 FAIL，空壳 / 孤儿 SEC、探针残留、两代产物、批量 3 首 not_landed → WARN + classification，`strict_warn` 下总 verdict=FAIL。
- `verify_animation_sample.py` — AnimationSampleAudit：UE 官方动画短片 `/Game/AnimationSample` 体检，范围聚焦「能否正确播放 / 官方样本是否完好」，不扫全工程。
- `repair_character_assets.py` — CharacterRepair：幂等「材质实例 → DiffuseColorMap 贴图」引用回接；默认 dry-run，仅 `MV_REPAIR_APPLY=1` 才写；贴图缺失即 FAIL 中止，无默认图顶替。
- `run_asset_audit.ps1` — 一键启动器（`Mode=Selftest|Verify|Report|All`），宿主侧不启动 UE commandlet。

## 依赖与边界

纯 stdlib，禁止 import `unreal`、禁止 `tools_parse_uasset.py`（硬编码 ver 1013，实测 `ver_ue4=522` / `ver_ue5=1018`）。报告走 `mv_report` envelope（无密钥指纹 + 逐项重算 + 自验），落 `Saved/MV/Log/<date>/`。负例注入在 `tempfile` 沙盒，绝不写 `Content/`。

## 已知限制

- 工程禁删约定（AGENTS.md:6）：残留只分类登记，脚本绝不删 / 改任何 `Content` 资产。
- 不解析 UE 包结构，只读原始字节 + 头部整数（版本硬编码解析会 `struct.error`）。
- 大包仅扫头部 4MB 字符串窗口（size / sha / header 仍全量）。
- 无密钥指纹防不住「改完重签并对齐 mtime」，自证以 `KNOWN_LIMIT=True` 标注。

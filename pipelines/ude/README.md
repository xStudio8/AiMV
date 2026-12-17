# pipelines/ude

## 模块职责

UDE（UE Dance Editor）数据契约驱动的批量 MV 生成 + 独立验收。绕开 UDE 云端 LDA（需登录），用 MusicBars / MotionBlocks 两张 DataTable + UE Sequencer API 离线生成。

## 关键文件与入口

- `ude_batch_contract.py` — 纯 stdlib 单一事实源：`derive_paths`/`derive_config`、`REQUIRED_*_CHECKS`、`levels_verdict`/`verify_bundle`、run_id 链、`ASSET_LAYOUT` 双布局登记、`disk_truth`。CLI `--selftest` / `--paths <song>`。禁止在别处拼路径模板。
- `build_manny_mv.py` — 单曲《彩虹节拍》SKM_Manny 完整 MV 生成器（严格回读版）：重定向 MorroMotion → 生成两张 DataTable → 建主序列 + 7 段机位 + 灯光 + 音乐 → 9 项 checks 现场重算。配置 `manny_mv.json`，入口 `run_manny_mv.ps1`。
- `build_batch_mv.py` — 批量编排：先对 `batch_mv.json` 每首做 19 项只读体检，eligible 的才复用 `build_manny_mv` 流程，落 ContentAudit + UDE_BatchMV envelope。入口 `run_batch_mv.ps1`。
- `generate_generic_mv.py` — 通用版（LanRuo 上台 + 4 机位等分切镜），配置 `generic_mv.json`，入口 `run_generic_mv.ps1`。
- `verify_ude_assets.py` — 宿主 Python 内容级验收：直接读 `.uasset` 字节（magic / 类名 / 行名 / SEC 集合），不解析包结构。CLI `--verify` / `--json` / `--report` / `--selftest`。
- `verify_ude_batch.py` — 批量外部验收：调 `CONTRACT.verify_bundle` 现场重算 + 磁盘真值 / 路径模板 / excluded 语义 / epoch 时序。CLI `--verify` / `--selftest` / `--latest` / `--layout`。
- `verify_ude_interfaces.py` — 跨文件接口契约自检（9 类：AST 符号 + JSON 真值 + 路径模板唯一性 + 门禁接线）。CLI 默认 / `--selftest`。
- `*.json` 三套配置；`run_*.ps1` 启动器（需先关闭 GUI 编辑器）。

## 依赖与边界

契约层纯 stdlib；生成器/编排器 import `unreal` + `mv_common` + 契约层；三个验收器纯 stdlib，不 import `unreal`。报告落 `Saved/MV/Log/<date>/`，统一 `mv-report/v1` envelope + `VERDICT` + 退出码 0/1。

## 已知限制

- UDE 官方 Generate Motion / Auto Camera 走云端 `api.mvnt.studio`（需登录），本地未登录无效果；本目录全部绕开。
- 不解析 UE 包结构：`tools_parse_uasset.py` 硬编码 ver 1013，实测 `ver_ue4=522` / `ver_ue5=1018` 会 `struct.error`，故只读原始字节 + 前 24 字节头整数。
- legacy（单曲实跑）与 batch（3 首歌隔离）两套资产布局并存，本轮只登记 + 交叉验证，不强行统一（会废弃已落盘资产）。
- 缺段落表的歌必须在配置里显式列 `excluded`，不静默跳过也不假造段落。

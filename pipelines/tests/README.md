# tests

## 模块职责

纯 Python 单测根目录，无 UE 依赖。覆盖布局门禁、分层约束、歌曲编排器行为，以及契约层与 UE 侧可测部分。

## 关键文件与入口

发现命令（Scripts/MV 下）：`python -m unittest discover -s tests -t .`

- `test_archive_layout.py` — 根目录只留内核 / 入口 / 已知工具；legacy 冻结区不得被 import；doctor guard 已移除。
- `test_no_stages_imports.py` — 分层门禁：`ue/` 不碰 DCC（`bpy` / `blender.exe`），全仓不再 import 旧 `stages` 包。
- `test_song_pipeline_contract.py` — 歌曲编排器行为：默认 `--stop-after=S4`、显式 stop-after、失败即停、`--skip`、`--dry` 不执行、未知阶段被 argparse 拒绝、真实分派 S0/S1/S5/S6。用注入的 `run_stage` 记录调用，不 pin 常量表。
- `test_render_layout.py` — render_layout 输出布局：路径约定 + 标记门控清理，全部用临时目录。
- `test_shot_plan.py` — 镜头事件计划：energy 1–5/缺失/非法、light 回退、cold 整段、节拍吸附、角色池、7 段全覆盖、frame_end 裁切、确定性与 `validate_plan`。
- `test_suno_parse.py` — 生产端默认 energy 全部 1–5、写盘前校验、`--rules` 非法值拒绝且不写盘。
- `test_camera_plan.py` — s09 re-export 与 `plan_section_shots` 兼容性；已改为 unittest，sys.modules 隔离假 `unreal`。
- `test_camera_motion.py` — 相机契约 rot 到 UE `(roll,pitch,yaw)` 的映射、orbit 每帧瞄准舞台锚点、dolly_in 向锚点移动、static/未知模板无键。
- `test_camera_config.py` — `camera_lock.json` 顶层导演字段优先、旧 `transform` 回退、缺字段默认值。
- `contract/` — 契约层单测，见其 README。
- `ue/` — UE 侧纯 Python 可测部分，见其 README。

## 依赖与边界

只 import 生产模块（`ue.stages.registry`、`mv_pipeline_song`、`contract.*`、`ue.*`），不 import `unreal`（`ue/` 测试用 fake unreal 注入 `sys.modules`）。写盘测试用 `tempfile`，不碰真实资产。

## 已知限制

- 部分测试读磁盘真实文件（`config/character_presets/*.json`、`workflow/s01_preprod/examples/sections.json`、`ue/*.py` 源码文本），换目录结构会失败。
- `test_spawnable_source.py` 用源码文本断言（`assertIn`），改实现写法会误报。
- 不覆盖 UE commandlet 实跑（需 UE 环境）。

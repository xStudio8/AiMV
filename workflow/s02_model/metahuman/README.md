# workflow/s02_model/metahuman · MetaHuman 工具链

Ada/Taro 加载验证、DNA/ControlRig 探查、Mutable Showcase 验收；gen4 无 morph，捏脸走 ControlRig/DNA。

## 模块职责

MetaHuman 捏脸/换装验证、DNA/ControlRig 探查、Mutable Showcase 验收、资产引用扫描与合并校验；含跨阶段角色编排器 `avatar_pipeline.py`（S1..S7，状态幂等、失败即停、报告落盘）。

## 关键文件与入口

- `avatar_pipeline.py` — `python avatar_pipeline.py <角色名> --pipeline arp|cc5|premade --source <模型.fbx> [--force] [--dry-run] [--skip S3,S5] [--assume-rig] [--manual-rig] [--song <键>] [--skip-doctor]`。
- `bind_to_metahuman.py` — Blender：`blender -b --factory-startup --python bind_to_metahuman.py`（无参数走 CONFIG；env `MV_TEMPLATE`/`MV_CHAR`/`MV_MESH`/`MV_SRC_ARM`/`MV_MAP`/`MV_OUT`/`MV_CLEAN`/`MV_PLACEHOLDER`/`MV_NORM`/`MV_VERIFY`/`MV_DROP_UNMAPPED`）。
- `auto_character_setup.py` — 编辑器内 `exec(open(...).read())`，材质自动装配。
- `mh_full_test.py` / `mh_deep_test.py` / `mh_mutable_showcase_test.py` — 捏脸/换装/Showcase 测试；deep 与 showcase 走 `UnrealEditor-Cmd.exe <proj> -run=pythonscript -script=Scripts/MV/workflow/s02_model/metahuman/<file> -unattended -nopause`。
- 其余 `mh_*` 为一次性探针/验收脚本（`mh_param_probe` / `mh_body_probe` / `mh_tc_suite` / `mh_showcase_level_test` / `mh_merge_verify` / `mh_audio_feasibility_test` / `mh_tc10_verify` / `mh_load_verify` / `mh_dupe_fullscan` / `mh_ref_probe` / `mh_ref_probe2`），模块级直接执行。
- `README_MH_SHOWCASE.md` / `SHOWCASE_ACCEPTANCE.md` — Showcase 说明与验收记录。

## 依赖与边界

- 多数 import `unreal` + `from mv_log import report_path, write_report`；`avatar_pipeline.py` 另 `from ue.preflight import check_cache` + `import mv_report`；`bind_to_metahuman.py` 用 `bpy`。
- **阶段之间不互相 import**；无 `steps.py` / `__init__.py`。

## 已知限制

- `avatar_pipeline.py` 的 S2 绑骨、S5 mesh 烘焙、S6 槽位+捏脸需 GUI 人工；`--skip-doctor` 显式跳过门禁并告警。
- 多数 `mh_*` 是一次性探针/验收脚本而非生产管线。
- `mh_ref_probe.py` 末尾 `print(json.dumps(...))` 但未 `import json`（会 NameError）；`mh_audio_feasibility_test.py` 的 `t_existing_perf` 恒返回 PASS。
- `mh_load_verify.py` 路径写死 `20261119`；`mh_dupe_fullscan.py` 的 `DIRS` 写死。

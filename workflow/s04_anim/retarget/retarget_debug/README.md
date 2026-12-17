# workflow/s04_anim/retarget/retarget_debug · 重定向调试探针

骨骼/姿态/静止产物/骨链排查，仅作历史对照，不进日常管线。

## 模块职责

一次性重定向调试探针集合：探测骨骼名、IKRig/Retargeter API、姿态与静止产物、骨链映射，供排查重定向问题时参考。

## 关键文件与入口

- `_probe_*.py` / `_anim_motion_probe.py` / `_batch_inputs_probe.py` / `_bone_api_probe.py` / `_fbx_chain_fix_probe.py` / `_final_chain_verify.py` / `_ikrig_probe.py` / `_ikrig_chain_probe.py` / `_lookat_probe.py` / `_lookat_pose_probe.py` / `_lookat_tracks_probe.py` / `_motion_path_probe.py` / `_motion_scan_probe.py` / `_overwrite_probe.py` / `_pose_final_probe.py` / `_pose_verify_probe.py` / `_raw_keys_probe.py` / `_raw_keys_probe2.py` / `_retarget_pose_calib.py` / `_rtg_mapping_probe.py` / `_rtg_ops_experiment.py` / `probe_bone_compare.py` / `probe_standard_rig.py` — 多为模块级直接执行、无正式 CLI docstring。
- `_chain_full_retarget.ps1` — 内调用 `-script=D:/Project/VirtualStudio/Scripts/MV/workflow/s04_anim/retarget_to_fbx_model.py`。

## 依赖与边界

- 均 import `unreal` + 自动上溯定位含 `mv_log.py` 的 MV 根并插入 `sys.path`；`probe_standard_rig.py` 用 `from mv_log import report_path`。
- **阶段之间不互相 import**；无 `steps.py` / `__init__.py`。

## 已知限制

- 仅作历史对照；一次性探针，非现役。
- 部分脚本（如 `_retarget_pose_calib.py`）被 `optimize_retarget.py` 注释引用为实现细节来源。

# workflow/s04_anim/debug · 动画阶段一次性调试脚本

骨架/权重/变形/ABP/IK 排查，不进日常管线。

## 模块职责

动画阶段一次性调试脚本集合：修复 ABP/IK 轨、探测姿态与舞蹈、解析 VMD、原生 Mannequin 冒烟测试，供排查动画问题时参考。

## 关键文件与入口

- `fix_abp.py` / `fix_b_c.py` / `fix_dance_ik.py` / `fix_full_ik.py` / `fix_ik_tracks.py` / `fix_single_node.py` / `disable_leg_ik.py` / `diag_pose.py` / `judge_pose.py` / `probe_abps.py` / `probe_dance.py`~`probe_dance7.py` / `probe_pose2.py` / `rebind_dance.py` / `scan_abp_strings.py` / `verify_leg_ik.py` / `_abp_drive_check.py` — UE 侧，多为模块级直接执行。
- `parse_vmd.py` — 纯 Python（struct/io/sys），硬编码 `PATH=D:\Project\VirtualStudio\Assets\VMD\侠客行-all.vmd`，统计足 IK 等关键帧幅度。
- `smoke_native_mannequin.py` — UE 无头：`UnrealEditor-Cmd.exe <uproject> -run=pythonscript -script="<本文件>" -nullrhi -unattended -nopause`；产出 `/Game/MV/NativeTest/Sequences/MV_NativeTest`。

## 依赖与边界

- 多数 import `unreal` + 自动上溯 `sys.path`；`parse_vmd.py` 仅标准库。
- **阶段之间不互相 import**；无 `steps.py` / `__init__.py`。

## 已知限制

- 一次性调试脚本，不进日常管线；硬编码资产路径；无正式入口契约。

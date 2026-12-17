# workflow/s04_anim/retarget · 动画重定向实现

GASP(Manny 骨架) → MMD 标准骨架 → 新 FBX 模型骨架的离线批量重定向，含静止动画陷阱防护、骨名翻译与 Retarget Pose 优化。

## 模块职责

把 UE 内置 GASP 动画离线重定向到 MMD 标准骨架，再重定向到目标 FBX 模型骨架，实现动画库与模型解耦；含 M2U→VRM4U 迁移 PoC 与重定向优化。

## 关键文件与入口

- `retarget_gasp_to_standard.py` — `UnrealEditor-Cmd.exe <uproject> -run=pythonscript -script="<本文件>" -unattended -nopause -nullrhi`；env `GASP_FULL=1` / `GASP_REGENERATE=1` / `GASP_CHUNK=N`；报告 `Saved/MV/Log/<YYYYMMDD>/_retarget_gasp_out.txt`。
- `retarget_to_fbx_model.py` — `UnrealEditor-Cmd.exe VirtualStudio.uproject -run=pythonscript -script="Scripts/MV/workflow/s04_anim/retarget/retarget_to_fbx_model.py" -nullrhi -unattended -nopause`；env `RTG_TO_FBX_FULL`/`REGENERATE`/`CHUNK`/`FORCE`/`SRC_ROOT`/`DST_ROOT`/`DST_MESH`/`DST_IKRIG`/`RTG`/`SAMPLE`；报告 `RTGToFBX_result.txt`。
- `retarget_m2u_to_vrm.py` — `UnrealEditor-Cmd.exe <uproject> -run=pythonscript -script="<本文件>" -Mode=Compare|Migrate -SourceMesh=... -TargetMesh=... -RTG=... -TargetPath=... -Anims=... -unattended -nopause`；报告 `retarget_m2u_to_vrm_result.txt`。
- `optimize_retarget.py` — 无显式 CLI；模块级顺序执行 A(兼容骨架)/B(脚趾链)/C(Retarget Pose 校准) 三段；结果写 `_retarget_optimize_out.txt`。
- `retarget_debug/` — 约 30 个一次性探针（仅历史对照）。

## 依赖与边界

- 四者均 import `unreal` + 自举 `sys.path` 到 MV 根；前三者 `from mv_log import report_path`（gasp 脚本还可选 `from mv_common import env_check`）；`optimize_retarget.py` 不 import mv_log（硬编码输出路径）。
- **阶段之间不互相 import**。

## 已知限制

- 静止动画陷阱：RTG 只有 source/target IKRig 无 op 栈时产出「骨架正确但全静止」动画，必须 `add_default_ops()` + 逐链 `set_source_chain` + moving 抽查；`GASP_REGENERATE=1` / `RTG_TO_FBX_REGENERATE=1` 原地覆盖修正早期静止产物。
- UE5.8 `EditorAssetLibrary.create_asset` 已移除改用 AssetTools；重名动画平铺会互相覆盖（计入 fail）；`MV_MIN_COMMIT_GB` 默认 8.0。
- `retarget_to_fbx_model.py`：骨名翻译（左肩→肩_l）；`add_retarget_chain` 失败返回 `Name("None")` 不抛异常；`get_ref_pose_transform_of_bone` 对不存在骨返回 identity 不能当存在性判断；目标 IKRig/RTG 必须与模型一一对应；默认只跑 1 支样本。
- `retarget_m2u_to_vrm.py`：PoC，默认拒绝执行（需 `M2U_VRM_ALLOW_POC=1`），产物不可作交付证据；正式迁移应走 `retarget_gasp_to_standard.py`。

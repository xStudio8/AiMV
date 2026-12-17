# workflow/s09_camera · 相机

UE 侧镜头切分/机位轨与相机对位门禁，Blender 侧 4 机位样张与导播计划、切镜点吸附节拍与朝向校验，以及两个「最初的声音」黑屏修复脚本。

## 模块职责

按段落切分镜头并绑定机位、校验相机对位，提供 Blender 侧机位精调与切镜吸附节拍工具，修复「最初的声音」相机 LOOKAT/朝向问题。

## 关键文件与入口

- `build.py` — 只 re-export `contract/shot_plan.py` 的 `plan_section_shots` / 常量 / `_beats_for_energy` / `_role`，保留 `@step("setup multi-camera cuts") setup_cameras(cfg, seq, total)`；owner `mv_pipeline_sections_fill.py` + `mv_pipeline_ue.py`。
- `steps.py` — `@step("D3", "相机对位", ...) d3_camera_aim(ctx)`，注册给 runner。
- `mv_master_cams.py` — `blender5.3 -b --factory-startup --python mv_master_cams.py`；4 机位样张 + 导播计划；模块级 `main()`。
- `refine_shot_cams.py` — `blender5.3 -b --factory-startup --python refine_shot_cams.py -- --shot <i>` / `python refine_shot_cams.py`；切镜点吸附节拍 + 朝向校验。
- `fix_camera_lookat.py` — UE commandlet：`UnrealEditor-Cmd.exe <uproject> -run=pythonscript -script="<本文件>" -nullrhi -unattended -nopause`；模块级 try/finally 写报告 `ChuyingCamFix_result.txt`。
- `fix_chuying_camera_aim.py` — UE commandlet：`UnrealEditor-Cmd.exe <proj> -run=pythonscript -script=<本脚本> -nullrhi -unattended -nopause`；入口 `run()`（同进程）/ `cli()`；报告 `ChuyingCameraAim_result.txt`。
- `dcc_cams.py` — `blender5.3 -b --factory-startup --python workflow/s09_camera/dcc_cams.py -- --shot <i>`；主循环 subprocess 段隔离。

## 依赖与边界

- `build.py` import `unreal` + `mv_common`(SEQX/TRKX/get_world/log/step) + `contract.shot_plan`；`steps.py` import `unreal` + `workflow._runner.core/ue_helpers` + `mv_report`，并动态 import 本目录 `fix_chuying_camera_aim.py`（自 `workflow/s02_model/adapters/chuying/` 迁入）调 `run()`；`mv_master_cams.py` 用 bpy + `from three_point_light import ...`（跨阶段指向 s08_light）；`fix_camera_lookat.py` 用 `unreal` + `mv_log.report_path`；`fix_chuying_camera_aim.py` 用 `unreal` + `mv_log.report_path` + `mv_paths.scene`；`dcc_cams.py` 用 bpy + `mv_dcc_core as core`。
- 越界：`steps.py` 动态 import s02 适配器；`mv_master_cams.py` 的 `three_point_light` import 只把自身 s09 目录插入 `sys.path`（实际会 ImportError）。

## 已知限制

- `steps.py` 注释：原实现用 subprocess 拉起 UE 会被模块级 `sys.exit(1)` 杀宿主，已改同进程 `run()`。
- `fix_camera_lookat.py` docstring 的 `-script` 仍是迁移前 `chuying/` 路径。
- `build.py`：超长镜头递归对半切、CROSSFADE 仅铺交叠区（真溶解由 S3 后处理遮罩实现）、相机运动 K 帧失败退化为 static。
- `refine_shot_cams.py`：吸附容差 8 帧、朝向容差 30°、缺相机 cut SKIP、Blender 5.2+ Action 分层 API 遍历。

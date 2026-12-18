# ue · UE 侧实现

## 模块职责
UE 侧全部实现：handoff 导入、前置门禁、序列组装、相机/角色绑定、报告落盘、MRQ 渲染与编辑器菜单。只依赖 `unreal` 与 `contract/`，禁止 import `bpy` 或启动 Blender。

## 关键文件/入口
- `pipeline.py` — `run_handoff()` / `run_legacy()` / `main()`：UE 单一入口，manifest→校验→导入→组装→落 mv-report，旧 CONFIG 流程保留；`main()` 的 `--manifest` 路由由测试直接调用，本模块无 `__main__` 块。
- `import_handoff.py` — `import_handoff(h)`：只读 manifest 路径导入模型/动作 FBX，导入后逐项确认资产存在。
- `preflight.py` — `check_handoff()` / `check_cache()`：离线校验清单 + 只读 Blender doctor 报告，缺失即拒绝。
- `common.py` — `env_check()` / `step()` / `finish()` / `spawn_character()` / `ensure_master()` / `add_anim_track()` / `align_length()` / `add_music_track()` / `add_camera_cut_section()`：两管线共用原语与步骤报告。
- `timeline.py` — `build_master()` / `ensure_section_sequence()` / `wire_sections()` / `align_master()`：按 sections.json 建 Master + SEC_* 并接 SubSequence 轨。
- `spawnable.py` — `add_actor_binding()` / `binding_id()`：spawnable 优先、possessable 回退的绑定与 CameraCut id。
- `report.py` — `build_report()` / `write_report()` / `verify_report()` / `verify_doctor_report()` / `read_report()` / `cc5_import_problems()`：mv-report/v1 envelope 单一事实源。
- `log.py` — `report_path()` / `write_report()` / `ensure_import_path()`：统一落 `Saved/MV/Log/<日期>/`。
- `render_mv.py` — `render_mv()` / `create_and_submit_job()`：读 render_config + 最高画质 CVars，创建并提交 MRQ Job。
- `editor_tools.py` — `register()` / `_exec_script()`：编辑器菜单栏 "MV 工具" 注册（import 即自动注册）。
- `assemble_song_master.py` — 逐歌 Master 组装：`MV_Master_<模型>` 嵌 SEC_* 引用；编辑器命令行 `MV_SONGS` 驱动。
- `mv_assemble_sequence.py` — 实验性独立装配路径（song_analysis + selection → `SONG_<id>`，不走 Master 链）；自述未接 step/finish 报告契约。
- `song_config_bridge.py` — `asset/config/<song_id>/*.json` → UE 原语入参桥接（语义 ID→/Game 路径映射）；被 `pipelines/orchestration/build_song_stages.py` import，有单测。
- `unpack_ue_pak.py` — 纯标准库解包未加密 UE `.pak`（zlib 分块 + SHA1 校验），独立 CLI。
- `stages/` — 阶段注册表与调度内核，见 `stages/README.md`。
- `XCC_Standard/` — XCC 换装标准化 PoC/Real 双链（见其 README；内含 `bpy` 脚本，属 ue/ 目录"不 import bpy"约定的显式豁免）。

## 依赖与边界
- 依赖 `contract/` 与 `unreal`；可被 workflow/、pipelines/、qa/ 与根入口 import。
- **不得** import `bpy`、不得启动 blender.exe；与 `tools/dcc_blender/` 严格分侧（AGENTS.md 依赖规则 2）。
- 跨 ≥2 阶段的一次性编排放 `pipelines/`，只读验收放 `qa/`；本目录只放 UE 侧实现。

## 命令/用法
- handoff 入口：根 `mv_pipeline.py` 设 `MV_HANDOFF` 后走 `ue.pipeline.run_handoff()`（见根 README「新入口：handoff 清单」）。
- 渲染：`UnrealEditor-Cmd.exe <proj> -run=pythonscript -script=Scripts/MV/render_mv.py`（见 `render_mv.py` docstring）。
- 报告自检：`python ue/report.py --selftest`（见 `report.py` docstring CLI）。

## 已知限制
- `report.py` 的指纹是无密钥 SHA256：改完重签并对齐 mtime 仍可伪造，源码以 `KNOWN_LIMIT` 显式标注。
- `timeline.write_markers()` 因 MovieSceneMarker API 未验证，任何失败都降级返回 0，不写 marker。

# tools · 编辑器菜单与一次性驱动

## 模块职责
编辑器菜单注册之外的辅助脚本集合：GUI 控制台驱动、被 bat / 菜单点名的一次性 commandlet 驱动、Blender 侧只读探针与离线一致性检查。非日常管线步骤；日常步骤在 `workflow/` 或 `pipelines/`，菜单挂载入口是 `ue/editor_tools.py`。

## 关键文件/入口
- GUI 控制台驱动（编辑器内 `import ...; run()`）：`_audio_driver_editor.py`（节拍驱动 Dust/KeyLight）、`_camera_shots_editor.py`（节拍卡点+推近运镜）、`_stage_lighting.py`（灯光三件套+雾+副歌换色）、`_fix_sections_in_editor.py`（修复 SEC_* 绑定）、`_verify_sections_in_editor.py`（验收 possessable 绑定解析）。
- 无头/commandlet 驱动：`_audio_driver_cmd.py`、`_stage_lighting_driver.py`、`_mv_polish_driver.py`（商业级优化批处理）、`_render_preview_driver.py`（编辑器 MRQ 出 10s 试片）、`_preview_range_driver.py`（切播放范围，`PREVIEW_RESTORE=1` 恢复）、`_optimize_stage_headless.py`（隐藏遗留/空白 Actor）。
- 段落/歌曲批量驱动：`_fill_driver.py`、`_run_sections_for_songs.py`、`_run_sections_one.py`、`_sections_driver_v2.py`（循环调 `mv_pipeline_sections` 建 Master+SEC）。
- Blender 只读探针：`_probe_divine_context.py`、`_probe_divine_cut_plugin.py`、`_probe_master_view.py`（不改用户偏好 / 不保存 .blend）。
- 离线检查：`_flow_consistency_check.py`（配置路径↔磁盘资产静态核对，不启动 UE）、`mcp_client_test.py`（HTTP 测 Unreal MCP 的 tools/list，不依赖 unreal）。
- 无 docstring 的一次性探针：`_mem_probe_src.py`、`_syspath_probe.py`。

## 依赖与边界
- 允许被编辑器菜单（`ue/editor_tools.py` 的 `SCRIPTS`）、bat / PowerShell 点名调用；`_flow_consistency_check.py` 可离线直跑。
- **不得**成为日常管线步骤（去 `workflow/` 或 `pipelines/`）；不得被 `contract/` 或 `ue/` 反向 import（AGENTS.md 七桶准入规则）。
- 多数脚本写死 `D:\Project\VirtualStudio` 与 `sys.path.insert`，只在当前工程布局下有效。

## 命令/用法
- GUI 控制台（各文件 docstring）：`import sys; sys.path.append(r"D:\Project\VirtualStudio\Scripts\MV"); import _debug._stage_lighting as sl; sl.run()`（其余同理，注意 docstring 里的 `_debug.` 前缀是迁移前遗留）。
- Blender 探针：`blender -b <任意 .blend> --python _probe_divine_cut_plugin.py`（见该文件 docstring）。
- 报告统一落 `Saved/MV/Log/<YYYYMMDD>/`（如 `_audio_driver_cmd_result.txt`、`_mv_polish_result.txt`）。

## 已知限制
- 多个 docstring 仍写 `import _debug.*`，而文件已迁到 `tools/`，照抄会 import 失败，需去掉 `_debug.` 前缀。
- `_mem_probe_src.py` / `_syspath_probe.py` 无模块 docstring，用途只能从代码判断。

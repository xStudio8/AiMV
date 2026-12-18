# acom · ACOM 换角/重绑定 + 通用 MRQ 渲染脚本集

> 基于 UE 官方 AnimationSample（《02_intro_beta》短片工程）的换角、重绑定、
> 材质模板与 MRQ 渲染实验/生产脚本集。约 81 个 .py + 75 个启动器 bat + 3 份设计文档。

## 共享层
- `acom_common.py` — 共享常量/工具与报告出口 `write_report()`（内部自举 Scripts/MV 走 `mv_log`，报告统一落 `Saved/MV/Log/<日期>/`）
- `_patch_bat_timeout.py` — 一次性补丁（bat timeout→ping），已执行完毕即弃

## 构建与新歌脚手架
- `build_firstsound_mv.py` / `build_fs_v2.py` — 《最初的声音》全量构建（v2 为干净重建）
- `new_song.py` — 新歌脚手架（只写 manifest 与模板文件）
- `build_material_templates.py` — PBR/NPR ×3 母材质模板体系（幂等）；`lights_min.py` 舞蹈区补光

## 材质管线三步 + Paragon 黄金标准
- `batch_reassign_materials.py` → `import_and_assign.py` → `material_auto_assign.py`；`paragon_material_pipeline.py` 统一入口；`fix_model_materials.py` Phong→PBR/NPR 升级；`verify_material_assign.py` 复核

## 换角/重定向链（compat → retarget → rebind）
- `check_skeleton_compat.py`（骨架兼容只读检查）→ `retarget_animsample_batch.py`（IKRig/RTG 批量重定向）→ `rebind_sequences.py`（镜头序列换角重绑）
- `schoolgirl_phase1/_pilot/_fixrig/_diag`、`convert_mh_to_spawnable.py` / `rebuild_spawnable.py` / `test_spawnable_order.py`（spawnable 转换与顺序）

## 渲染
- `render_song.py` — 通用 MRQ 分批渲染器（读 `songs_manifest.json`/`render_jobs.json`，现役入口）
- `render_firstsound_batched.py` / `render_intro_batched*.py` — 分批续渲 + 音频 mux（内存规避/断点续渲）
- `patch_missing_frames.py` / `patch_cut_points.py` — 补丢帧 / 卡点改 CameraCut（可回滚）

## 诊断与探针（24 个 probe_* + 10 个 diag_*/diagnose_*）
全部只读 API/资产探测或现场诊断（媒体墙、白屏、材质持久化、ImagePlate、
spawnable/MRQ warmup 等）。commandlet 下 print 不进重定向日志——本目录脚本
已统一经 `acom_common.write_report` 落盘报告（`Saved/MV/Log/<日期>/`）。

## 说明
- bat/ 启动器（Scripts 根的 `acom_*.bat` 与本目录 `bat/`）均为绝对路径调用，逐个对应 py
- `check_*`/`verify_*`/`cleanup_test_asset.py` 为复核与清理类；`hide_input3.py` 为可回滚的现场规避
- 设计文档：`AnimationSample_角色替换设计.md`、`AnimationSample_分析报告.md`、`GUI_执行说明.md`

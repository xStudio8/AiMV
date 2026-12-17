# pipelines

## 模块职责

跨 ≥2 阶段的一次性编排器：把 S1/S2 段落骨架、S3 内容填充、工程 setup、UDE/WuWa 批量链串成可运行流程。只编排，不实现建模/渲染本身（实现在 `workflow/sNN/`）。

## 关键文件与入口

- `orchestration/setup_mv_project.py` — 首次搭建：建 `/Game/MV` 目录、复制舞台地图、4 台电影相机、导入 LanYing FBX、建 `MV_Master` + 白膜预演场景。幂等可重跑；commandlet 或编辑器 `py <file>`。
- `sections/mv_pipeline_sections.py` — S1+S2 入口：`sections.json` → Master + `SEC_*` 空时间轴骨架，不生成镜头内容。报告 `MVPipe_Sections_result.txt`。
- `sections/mv_pipeline_sections_batch.py` — 多歌曲版 S1+S2 commandlet，读 `outfit_map.json` 逐首建 Master/SEC_*；`MV_DRY=1` 只构建不保存。
- `sections/mv_pipeline_sections_fill.py` — S3：把 `SEC_<id>` 空骨架填成相机切轨 + 灯光片段；角色动画由 ABP 独立驱动，不进 Sequencer。失败不落盘。
- `native/mv_pipeline_mmd.py` / `native/mv_pipeline_ue.py` — 两条单序列工作流（FBX 模型 + 离线重定向动画 / UE 原生模型 + 内置动作），由根 `mv_pipeline.py` 的 `PIPELINE` 选择。
- `build.py` — 主序列装配与音乐轨的共享实现，被 setup 与 UE 管线复用。
- `bindings/bind_song_characters.py` — 按 `outfit_map.json` 在 GUI 编辑器会话内逐歌绑活体角色 + 动画轨。
- `steps.py` — D2 Master_Seq 装配的 step 注册（inspect/validate）。
- `sections/ue_master_assemble.py` — 规范 3.1/3.2 的 `SEQ_Master_MV` 总轴：子序列嵌套 + Level Visibility + 音频总轨，编辑器内执行。
- `ude/`、`wuwa/` — 两条批量链，见各自 README。

## 依赖与边界

可 import `contract/`、`ue/`、`workflow/`、`mv_common`/`mv_sections`/`mv_timeline`/`mv_paths`。多数入口 `import unreal`，只能在 UE commandlet / 编辑器运行。阶段实现归 `workflow/sNN/`，只读验收归 `qa/`。报告落 `Saved/MV/Log/<date>/`。

## 已知限制

- 多数入口硬编码工程路径（`D:\Project\VirtualStudio`）与歌曲/资产路径，换机器需改。
- `bindings/bind_song_characters.py` 必须在 GUI 编辑器执行：`-game` 渲染只解析「同会话创建并落盘」的 Possessable，commandlet 无效。
- `sections/ue_master_assemble.py` 读 `MV/pro/shots/shots_breakdown.json`（相对工程根），非 UE 环境只做 dry_run。
- `sections/mv_pipeline_sections.py` 内联最小 CONFIG（须与 `mv_pipeline.CONFIG_MMD` 保持一致）；S3 接内容生成时需换完整配置。
- 舞蹈轨为硬切（同轨不允许重叠 section），真溶解由 S3 后处理遮罩完成。

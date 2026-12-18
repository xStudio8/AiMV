# s11_render — 渲染阶段

## 职责
配置 UE PostProcess 的**渲染效果部分** + 逐镜头渲染输出序列帧

## 输入
- s09 锁定的镜头表
- `suno_style.json` 情绪曲线（缺时回退 `sections.json` 的 `light`）
- s10 产出的颜色参数 `color_grade.json`
- s07 / s08 的特效 / 灯光配置

## 输出
- `Saved/MV/pp_settings.json`（调色 + 效果合并表）
- 已写入并保存的 `MV_PostProcess`（关卡 `/Game/MV/Maps/MV_Stage`）
- 原始序列帧（EXR / PNG / MP4）

## s11 内部子步骤
| 子步骤 | 单一功能 | 实现 | 验收 |
|---|---|---|---|
| S11-1 | 锁定镜头数据（相机剪辑覆盖全片、时长锁定） | `steps.py::s11_shot_lock` | 镜头无抖动，时长与 `sections.json` 一致 |
| S11-2 | 配置 UE PostProcess 参数 | `pp_config.py` + `workflow/_ue_tools/config_pp.py`（主档写 PPV） + `pp_track.py`（逐段写 Master 相机属性轨） + `stage_cast.py`（按歌的 `character_pack.json` 控制出镜角色）；统一由 `steps.py::s11_postprocess` 的 `fix` 调用 | 关卡与 Master 均保存，视口预览符合预期 |
| S11-3 | 逐镜头渲染序列 | `ue/render_mv.py`（MRQ 入口） | 帧序列完整，无渲染错误 |
| S11-4 | 渲染质量检测 | `steps.py::s11_render_qc` | 无零帧 / 异常小文件，黑帧人工复核 |

## 子模块
| 文件 | 单一功能 |
|---|---|
| `pp_config.py` | 情绪曲线 → 渲染效果档，与 s10 调色合并为 `pp_settings.json` |
| `pp_track.py` | S11-2b：把 `sections[]` 的 8 个渲染效果字段（bloom/景深/运动模糊/暗角/AO/SSR）写成 Master 相机组件的 PostProcess 属性轨，写前复制备份并保存 Master |
| `stage_cast.py` | S11-2c：按 `asset/config/<song_id>/character_pack.json` 的 `actor`/mesh 名单设置 `SkeletalMeshActor` 与 `BP_*_C` 角色的 `bHidden` 并保存关卡；名单匹配为 0 或缺清单时不动任何角色（返回 warning）；报告落 `Saved/MV/Log/<date>/misc/stage_cast.json` |
| `render_config.py` | 渲染常量（分辨率/帧率/输出/歌曲映射） |
| `steps.py` | D4 门禁 + S11-1 / S11-2 / S11-4 |

## 分工边界
- 调色（Color Grading / LUT / Tonemapper / 白平衡 / 饱和 / 对比）→ s10_color
- 渲染效果（Bloom / DOF / Motion Blur / AO / SSR / 暗角）→ 本阶段
- UE PostProcess **不在 s12_post**：它是渲染管线内部设置，必须在按帧渲染之前配置并保存关卡

## 约束
- 镜头未锁禁止渲染（S11-1）
- PostProcess 必须在渲染前配置完毕且关卡已保存（S11-2）—— MRQ 是独立进程从磁盘读 .umap
- 逐段效果必须写进 Master 序列的相机 PostProcess 属性轨并保存 Master（S11-2b）—— 只写 `pp_settings.json` 的 `sections[]` 不参与渲染；写前把 .uasset 复制备份到 `Saved/MV/_Bak/`（带时间戳，不移动/删除资产）
- 不负责外部合成（s12）

## 验收
- [ ] S11-2 `fix` 报告 `level_saved=true`，`skipped` 为空
- [ ] 序列帧完整，无黑帧 / 穿帮

# Blender 影视短剧工作流（drama）

## 模块功能
参考开源 Blender 影视流程（00_Layout~10_Grading 的 check/fix 幂等对、doctor 门禁、
阶段模板、矩阵验收体系），在本项目落地**短剧**专用 Blender 管线。
与 MV 主线（s01~s13，UE 侧装配）的关系：短剧逐镜计划/多角色绑定/对白口型由本
模块生产，逐镜成片仍在 Blender 内完成 EXR→合成→VSE，或经 handoff v1 交 UE 装配。

## 数据链（spec 012 已有能力，本模块消费不复制）
```
contract/drama_sections.py        分场契约（DramaScript/Shot，帧表）
contract/drama_asset_catalog.py   资产目录（DuckDB/JSON 双后端）
pipelines/drama/drama_handoff.py        逐镜计划 drama-plan/v1 + 主干 sections
pipelines/drama_episode_pipeline  单集编排器
workflow/s04_anim/lipsync/        口型任务清单 lipsync-manifest/v1
workflow/s12_post/tts_adapters/   TTS/字幕 cue
```

## 阶段映射（参考项目 → 短剧）
| 参考阶段 | 短剧阶段 | 差异 |
|---|---|---|
| 00_Layout | d00_Plan | 输入由 music beats 换成 drama_sections.json + drama_plan.json |
| 01_Model | d01_Model | 不变：米制/30fps/AgX/命名前缀 |
| 02_Rig | d02_Rig | 不变：Auto-Rig Pro 绑定产物 |
| 03_Physics | d03_Physics | 不变：Cloth 烘焙缓存 |
| 04_Animation | d04_Perf | 表演动画按 drama_plan 逐镜绑定多角色（非单曲舞蹈套用） |
| （新增） | d05_Voice | TTS 对白轨 + 口型任务；镜内无角色/缺 wav 显式失败 |
| 05_Set | d06_Set | GN 分布场装配 + 机位 |
| 06_Light | d07_Light | 三点光 + EXR 标准 |
| 07_Effects | d08_FX | Emission 特效（音乐节拍换成镜头情绪标签） |
| 08_Render | d09_Render | EXR 帧序列，逐镜目录 |
| 09_Compositing | d10_Comp | Cryptomatte 合成树 |
| 10_Grading | d11_Grade | VSE 装配：镜头累计对齐 + 字幕轨 |

## 检查点体系（函数名制）
8 步 check/fix 幂等对，映射见 `registry.py`：
```
01 spec   → d00_Plan    交付规格基准（30fps/AgX/分辨率，SPEC 单一事实源）
02 role   → d01_Model   角色素材
03 perf   → d04_Perf    逐镜表演绑定（drama_plan 帧区间一致性）
04 voice  → d05_Voice   对白覆盖率（SOUND strip 并集 ≥ 90%，对齐参考项目 music 步）
05 camera → d06_Set     相机与切镜
06 light  → d07_Light   灯光与世界
07 render → d09_Render  渲染输出
08 post   → d10_Comp    合成与输出总线
UNCHECKED: d02_Rig、d03_Physics、d11_Grade（无检查点背书，显式登记）
```

## 运行
```powershell
python Scripts/MV/workflow/drama/cli.py registry                  # 注册表机判
python Scripts/MV/workflow/drama/cli.py steps -Mode check         # 全量 check（blender 子进程）
python Scripts/MV/workflow/drama/cli.py doctor                    # 三套门禁
```
master .blend 落 `Assets/mv/pro/`（与参考项目同约定）；报告/日志统一
`<项目>/Saved/MV/Log/<YYYYMMDD>/`（mv_log 出口）。

## 边界
- 不改主干 `ue/pipeline.py` 入口语义：短剧交 UE 装配仍走 handoff v1 + sections。
- 跨尺度体系禁止混拼（初音 ≈20 单位 / LanRuo ≈133 单位）。
- UE 命令行 pythonscript 不可用——UE 段走编辑器内执行；本模块 Blender 段走 `-b` 无头。

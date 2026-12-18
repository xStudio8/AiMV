# MV · 音乐 MV 制作管线 (v2.2)

> v2.2（2026-11-30）：收敛为 handoff v1 → UE 单一入口 → spawnable 装配 → 预览像素门禁 → 分批 MRQ；旧双派发只保留 shim/归档
> v2.0.0（2026-11-04）：双管线统一调度 + 失败不落盘 + 报告必写 + 环境前置检查 + 文档路径全量更正
> v2.0.1（2026-11-04）：舞蹈编排硬切去误导 WEIGHTED、超长镜头递归切分、无音乐时序列对齐舞蹈时长、报告路径去硬编码
> v2.1（2026-11-05）：MMD→Blender→FBX→UE 工作流定版；功能化重组（mmd/ animation/ retarget/ _debug/）；
> 端到端全链路：素材 → 动画库 → 段落时序（Suno 结构）→ MV_Master 拼接 → 渲染成片

按 `Scripts/MV/pipelines/README.md` 实现「模型 / 舞蹈解耦」的两条工作流。

## 公开入口（路径固定，勿移动）

| 入口 | 作用 | 实际命令（取自源码 docstring） |
|---|---|---|
| `ue/pipeline.py` | **UE 唯一生产入口**：只读 handoff v1，装配 + 报告；缺清单立即失败 | `python Scripts/MV/ue/pipeline.py --manifest <handoff_manifest.json> --song-id <song_id> --mode assemble` |
| `mv_pipeline.py` | 兼容 shim（历史双派发已废弃），只转发到 `ue/pipeline.py` | `UnrealEditor-Cmd.exe VirtualStudio.uproject -run=pythonscript -script="D:/Project/VirtualStudio/Scripts/MV/ue/pipeline.py" -nullrhi -unattended -nopause` |
| `pipelines/orchestration/mv_pipeline_song.py` | 歌曲驱动编排 S0..S6，默认跑到 S4；纯 Python，不 import unreal | `python Scripts/MV/pipelines/orchestration/mv_pipeline_song.py --song 彩虹节拍 [--stop-after S2 --skip S1 --dry] [--real]` |
| `pipelines/orchestration/mv_pipeline_batch.py` | 多歌曲批量校验 S0..S4；检查项由 `contract/song_checks.json` 配置驱动 | `python Scripts/MV/pipelines/orchestration/mv_pipeline_batch.py [--songs 彩虹节拍,青云之恋] [--checks <json>] [--real] [--dry]` |
| `render_mv.py` | 兼容 shim：`--mode preview` 短片像素验收，`--mode full` 60 帧分批 MRQ | `python Scripts/MV/render_mv.py --song-id <song_id> --mode preview --frames 0-299` |
| `verify_mv_full.ps1` | 总门禁：handoff、`mv-report/v1`、短预览像素报告；FAIL/UNKNOWN/incomplete 均阻断 | `powershell -File Scripts/MV/verify_mv_full.ps1` |
| `workflow/s01_preprod/analyze_song_library.py` | 只读歌曲库索引：音频/文档/成片/残留统计、配置关联、失效路径与风险标记 | `python Scripts/MV/workflow/s01_preprod/analyze_song_library.py --root MV/music --config-root Scripts/MV/asset/config --report Saved/MV/Log/<日期>/song_library_index.json` |
| `workflow/s01_preprod/verify_song_bindings.py` | 只读绑定对账：角色/主序列/舞台 MATCH/DRIFT/MISSING；负例自检 | `python Scripts/MV/workflow/s01_preprod/verify_song_bindings.py --config-root Scripts/MV/asset/config --report Saved/MV/Log/<日期>/song_binding_drift.json` |
| `contract/SONG_MATCH_POLICY.md` | 歌曲匹配与舞美策略权威说明；机器可读事实源是 `asset/config/match_policy.json` | 文档，不直接执行 |

入口实现分别在 `ue/pipeline.py`、`ue/stages/registry.py`、`ue/stages/assemble.py`、`ue/render_mv.py`、`workflow/s01_preprod/handoff_verify.py`、`workflow/s11_render/verify_render_frames.py`；旧调度器只在 `legacy/ue_pre_separation/` 归档。

## 歌曲匹配与舞美策略（只读分析）

策略权威说明见 `contract/SONG_MATCH_POLICY.md`；机器可读唯一事实源是 `asset/config/match_policy.json`。修改权重/硬过滤/默认回退只改这一个 JSON，不改 Python 常量。逐歌参数仍只在 `asset/config/<song_id>/`。

```bash
python Scripts/MV/workflow/s01_preprod/analyze_song_library.py --root MV/music --config-root Scripts/MV/asset/config --report Saved/MV/Log/<日期>/song_library_index.json
python Scripts/MV/pipelines/song/mv_song_match.py --song <song_analysis.json> --out <selection.json>
python Scripts/MV/workflow/s01_preprod/verify_song_bindings.py --config-root Scripts/MV/asset/config --report Saved/MV/Log/<日期>/song_binding_drift.json
python Scripts/MV/workflow/s01_preprod/verify_song_bindings.py --selftest-negative
```

索引/对账全程只读音乐库、配置与 UE 资产；`DRIFT`/`MISSING` 只报告不自动修复，版权/重复版本只标记不删除。任何策略或配置改动后仍需复跑规范测试与总门禁。

## 目录索引（模块功能地图，2026-11-29 盘点）

| 目录 | 功能 | 备注 |
|---|---|---|
| `acom/` | 官方 AnimationSample 换角/重定向/材质模板 + MRQ 渲染实验与生产脚本（86 文件 + 75 启动器 bat） | 报告统一走 `acom_common.write_report` |
| `contract/` | 纯数据契约：paths/sections/beats/light_presets/handoff/character_preset/standards/mv_library/song_checks/match_policy（不 import unreal/bpy） | 策略权威说明见 `SONG_MATCH_POLICY.md` |
| `tools/dcc_blender/` | Blender DCC 根内核：分段子进程防 OOM、求值帧映射、灯光色板、.bak 备份 + write_handoff；`send2unreal/` 为 send2ue 无头自动推送角色到 UE | |
| `asset/` | 中间层资产库：风格匹配 `library_manifest.json`（fx/lighting/scenes/cameras）+ 可选 `drama_assets.duckdb` | 打分规则见 `mv_match.py`；README 有已核验说明 |
| `pipelines/` | 编排实现：setup_mv_project、sections(+fill)(+batch)、mmd/ue 双管线、mv_song_workflow、ude/、wuwa/ | |
| `qa/` | 只读验收：资产审计、交付标准、GASP 重定向检查、歌曲库索引、歌曲绑定对账、asset_audit/ 等 | 索引/对账报告落 `Saved/MV/Log/<日期>/`；不写来源文件 |
| `tools/` | 编辑器菜单外的一次性驱动/探针/分析器（含 check_stage_configs、play_gasp_all、mv_match 冒烟等） | |
| `ue/` | UE 侧实现：pipeline/preflight/timeline/spawnable/report/log/render_mv/editor_tools/assemble_song_master/song_config_bridge/unpack_ue_pak + `stages/`（注册表与调度内核）+ `XCC_Standard/`（换装标准化双链） | |
| `workflow/` | s01–s13 阶段目录（steps/build/dcc_*）+ `_runner/`（调度）+ `_ue_tools/`（PP 唯一写入口）+ `_shared/`（预留） | 阶段四动作样板见 `workflow/_runner/config_steps.py` |
| 根内核 | `mv_match.py`（统一打分实现）+ 7 个兼容 shim（mv_common/mv_log/mv_paths/mv_report/mv_sections/mv_timeline/mv_dcc_core → 各真身）+ 4 个公开入口 | shim 保留一个发布周期后回收 |

历史阶段名：`s06_procedural` 已并入 `s06_pcg`（不再有独立目录），
`workflow/s13-剪辑`（剪辑链由 s12_post 承担）。
s11_render 下的 `PostProcess.py` 已删除（2026-11-27，空文件与 pp_config.py 职责重叠，见 s11_render/README.md「PostProcess 归属」节）。

## 端到端全链路（十大环节 × 模块映射）

```
┌─① 素材层────────────────────────────────────────────────────────────────┐
│  Assets/mmd/pmx/<模型>/        PMX + tex/toon/spa（模型源）              │
│  Assets/mmd/vmd/<舞名>/        *.vmd（舞蹈/表情/相机源）                 │
└──────────────┬──────────────────────────────────────────────────────────┘
               ▼ ② Blender 矫正修复（Scripts/MV/workflow/s02_model/adapters/mmd/export_mmd_from_blender.py）
│  Assets/mmd/pmx/<模型>-fbx/   修复后 FBX + ue_import_manifest.json        │
└──────────────┬──────────────────────────────────────────────────────────┘
               ▼ ③ UE 导入（workflow/s02_model/adapters/mmd/import_mmd_fbx.py，读清单成套导入）
│  /Game/Characters/NPR/<模型名>/        模型网格 + 同骨架 Skeleton        │
│  /Game/Characters/NPR/VMD/             舞蹈/表情动画（Blender 同源，骨架天然匹配） │
└──────────────┬──────────────────────────────────────────────────────────┘
               ▼ ④⑤ 动画重定向 + 复用已有动画片段（workflow/s04_anim/retarget/）
│  GASP 1879 支 (Manny) ──retarget_gasp_to_standard──▶ /Game/Characters/Motions/Retargeted_GASP/ │
│      （标准骨架）──retarget_to_fbx_model──▶ Retargeted_GASP_To_FBX/（模型骨架） │
│  兼容骨架直连：lanruo_Apose_Skeleton 已挂 MMD_Standard_Mesh_Skeleton，同名骨零重定向直播 │
│  VMD 烘焙动画（MMD/VMD/）同骨架直连，无需重定向                          │
└──────────────┬──────────────────────────────────────────────────────────┘
               ▼ ⑥⑦ 音乐解析 + Suno 结构时间序列（mv_sections.py 纯离线）
│  Assets/MV/<歌名>/sections.json   Intro/Verse/PreChorus/Chorus/Outro 段落表 │
│  秒→帧换算 + 重叠校验 + 帧表（单一事实源，人工填或 Suno 自动生成）         │
└──────────────┬──────────────────────────────────────────────────────────┘
               ▼ ⑧ MV_Master 拼接（mv_timeline.py + pipelines/sections/mv_pipeline_sections.py）
│  /Game/MV/Sequences/<歌名>/Sections/                                     │
│    MV_Master_<模型>  导演层：SubSequence 轨 + 音频轨 + 段落对齐（6426 帧）│
│    SEC_<段落> ×N     每段子序列（内容层按段填充：动画/相机/灯光）          │
│  兼容旧单序列：mv_pipeline.py（mmd/ue 双管线）仍可出单条 MV_Master         │
└──────────────┬──────────────────────────────────────────────────────────┘
               ▼ ⑨⑩ 渲染音乐 MV 视频（render_mv.bat + Content/Python/mv_render_executor.py）
│  MRQ（Movie Render Queue）→ PNG 序列 → FFMPEG 合成 H.264 MP4             │
│  产物 Saved/MVRender/；FPS 用 MV_FPS 环境变量（须与 CONFIG_*["FPS"] 一致）│
└──────────────────────────────────────────────────────────────────────────┘
        ↑ 全程报告：Saved/MV/Log/<YYYYMMDD>/（mv_log.py 统一落盘）
```

> ⑨⑩ 渲染出「10s 试片」快速验证流程（切播放范围 → render_mv.bat → 恢复全长）：切范围/恢复用
> `_preview_range_driver.py`、出片用 `_render_preview_driver.py`，说明见 `Scripts/MV/tools/README.md`。

| 环节 | 模块 | 输入 → 输出 |
|---|---|---|
| ① 素材 | `Assets/mmd/{pmx,vmd}/` | PMX/VMD 源文件 |
| ② Blender 矫正 | `workflow/s02_model/adapters/mmd/export_mmd_from_blender.py` | PMX/VMD → 修复 FBX + 清单 |
| ③ UE 导入 | `workflow/s02_model/adapters/mmd/import_mmd_fbx.py` | FBX → `/Game/Characters/NPR/` 资产 |
| ④⑤ 重定向+复用 | `workflow/s04_anim/retarget/`（GASP 全量 / FBX 模型 / 校验） | 动画库与模型解耦，换模型零重导 |
| ⑥⑦ 音乐解析+段落时序 | `workflow/s01_preprod/suno_parse.py` → `mv_sections.py` + `sections.json` | 歌曲结构（歌词标记/CSV/JSON）→ 帧表（Suno 段落） |
| ⑧ MV_Master 拼接 | `mv_timeline.py` + `pipelines/sections/mv_pipeline_sections.py` | 段落表 → Master + SEC_* 子序列 |
| （替代路径）单序列组装 | `mv_pipeline.py`（mmd/ue 双管线） | 配置 → 单条 `MV_Master_<模型>` |
| ⑨⑩ 渲染 | `render_mv.bat` + `mv_render_executor.py` | LevelSequence → MP4 成片；启动 MRQ 前先跑 `--doctor --strict` 门禁（`MV_SKIP_DOCTOR` 显式跳过并告警），失败 / 缺 PNG / mux 失败一律非零退出 |


## 核心原则：内置动画分层复用
- UE 内置 GASP 动画先离线重定向到 **MMD 标准骨架**（`Retargeted_GASP`），再重定向到 **新 FBX 模型骨架**（`Retargeted_GASP_To_FBX`），动画库与模型解耦。
- 换 `DANCE_ANIM` 即换动作；换模型时只需对该模型跑一次 `workflow/s04_anim/retarget/retarget_to_fbx_model.py` 产出同骨架动画目录。
- 动画与 `CHAR_MESH` **必须绑同一个 Skeleton**；建轨前 `assert_skeleton_match()` 会拦住错配（否则 `params.animation` 写进去了但画面不动）。
- 两条工作流共用同一套「上台 + 绑定 + 多机位 + 音乐对齐 + 保存」组装逻辑。

## 历史双管线（不再作为入口）
以下两表只作资产/动画来源说明；`mv_pipeline.py` 的 `PIPELINE=auto|mmd|ue` 已废弃，
生产入口统一为 `ue/pipeline.py --manifest ...`。

| 历史工作流 | 模型来源 | 舞蹈来源 | 历史实现模块 |
|---|---|---|---|
| A. MMD / FBX 模型 | PMX → Blender 修复 → FBX 导入（`/Game/Characters/NPR/<模型名>/`） | `Retargeted_GASP_To_FBX/` 或 `MMD/VMD/` 同源动画 | `pipelines/native/mv_pipeline_mmd.py` |
| B. UE 原生模型 | UE SkeletalMesh（如 Mannequin） | UE 内置动作（异骨架经 IKRetargeter） | `pipelines/native/mv_pipeline_ue.py` |

**主序列按模型派生**：`MASTER_SEQ=None` 时自动生成 `/Game/MV/Sequences/<MV名>/MV_Master_<模型名>`
（模型名取 CHAR_MESH 基名，去 `SK_` 前缀与 `_Apose` 后缀：`SK_iva`→`MV_Master_iva`，`lanruo_Apose`→`MV_Master_lanruo`）。
同一首歌换模型即生成不同的 MV 主序列，互不干扰；入口的 `check_song` 会先报告"新歌曲/之前跑过"。

两个管线各自一个 `CONFIG` 区（`CONFIG_MMD` / `CONFIG_UE`），公共底层函数在 `mv_common.py`
（上台/绑定/动画轨/音乐对齐/音频轨/保存/结果报告）。
结果：`Saved/MV/Log/<YYYYMMDD>/MVPipe_MMD_result.txt` / `MVPipe_UE_result.txt`（见「日志与中间文件」）。

## 唯一入口：handoff 清单（Blender → UE 单向）

Blender 侧导出器必须调用 `tools/dcc_blender/write_handoff.py`，产出：

- `<导出目录>/handoff_manifest.json`（权威 v1 清单）
- `<导出目录>/handoff.meta.json`（exporter / exported_at / fingerprint）
- 重复导出时保留 `*.historical.*.json`，不静默覆盖历史

UE 侧只吃清单，不启动 Blender，也没有 CONFIG 回退：

```powershell
python Scripts/MV/workflow/s01_preprod/handoff_verify.py <导出目录>/handoff_manifest.json
python Scripts/MV/ue/pipeline.py --manifest <导出目录>/handoff_manifest.json --song-id <song_id> --mode assemble
```

也可用 `MV_HANDOFF`，但 `--manifest` 优先；两者都缺时立即失败并输出期望路径。
前置检查 `ue.preflight.check_cache` 只读 Blender 落盘的 doctor 报告
（`Saved/MV/Log`），缺失或校验失败即拒绝。

## 标准用法
1. **首次**搭建舞台 / 主序列：`pipelines/orchestration/setup_mv_project.py`
2. 编辑唯一配置源 `Scripts/MV/asset/config/<song_id>/`（`song.json` + `sections.json`），不再改 `mv_pipeline.py` 的 CONFIG 区
3. **无头装配**（先关闭 GUI 编辑器，避免 OOM；低内存启动器 `launch_editor.bat`（仓库根））：
   ```powershell
   python Scripts/MV/workflow/s01_preprod/handoff_verify.py <导出目录>/handoff_manifest.json
   python Scripts/MV/ue/pipeline.py --manifest <导出目录>/handoff_manifest.json --song-id <song_id> --mode assemble
   ```
4. 编辑器打开 `MV/Sequences/<MV名>/MV_Master` 验收。
5. **编辑器精修（可选）**：`ue/stages/assemble.py` 已用 spawnable 绑定角色/相机/灯光并写节拍/能量驱动 CameraCut（缺数据回退四等分）；如需额外灯光轨或推近运镜，再打开 `/Game/MV/Maps/MV_Stage`，在 Python 控制台执行：
   ```python
   import sys; sys.path.insert(0, r"D:\Project\VirtualStudio\Scripts\MV\tools")
   import _stage_lighting as sl; sl.run()      # 三件套+双rim+雾；逐段灯光轨（按 SEC 本地播放范围写帧）
   import _camera_shots_editor as cs; cs.run()  # 节拍切镜 + 每镜头 dolly-in 运镜
   ```
   两个工具幂等可重跑；跑完 Ctrl+S 保存关卡。灯光轨曾把绝对帧写进从 0 开始的 SEC 序列，导致大部分关键帧落在播放范围外、换色看不出来 —— 已改为读 `get_playback_start/end`。
6. 用 MRQ（第七步）渲染出片。

## Blender 制作 MMD（上游素材，工作流 A 的 ①② 环节）

MMD 素材（PMX / VMD）先在 Blender 里矫正修复再导 FBX（UE 端无需再修）。源素材分目录：`MV/pro/lib/char/mmd/pmx/<模型>/` 放模型（PMX + 贴图），`MV/pro/lib/char/mmd/vmd/<舞名>/` 放 VMD 动作/相机；Blender 导出产物放 `MV/pro/lib/char/mmd/pmx/<模型>/<模型>-fbx/`（与模型源同目录，便于核对）。`Assets/MMD_blender_export/` 已作废。环境已就绪：Blender `5.3`（路径由 `blender_env.ps1` / `blender_workflow.py --env` 自动解析，本机 `F:\tool\art\BlenderNPR\blender.exe`）+ `mmd_tools`，另有 `miku_miku_toon`、`cats_blender_plugin`、`mcp` 与 `bl_ext.blender_org.mpfb`（MPFB 2.0.18）插件。

**MCP 已配置**：`C:\Users\Admin\.codebuddy\mcp.json` 中 `BlenderMCP`（`uvx blender-mcp`，`disabled: false`）已启用。新加入的 MCP server 需**重开会话 / 重载 MCP** 才会出现在 AI 工具列表；在此之前按下面的手动步骤操作。

Blender 侧功能（脚本 / 说明）统一放在 `workflow/s02_model/adapters/mmd/` 与 `tools/dcc_blender/`，详见 `workflow/s02_model/adapters/mmd/README.md` 与 `tools/dcc_blender/README.md`。

**工程源**：MMD 源素材现按模型分目录存放于 `MV/pro/lib/char/mmd/pmx/<模型>/`（PMX + 贴图；VMD 动作/相机在同级 `vmd/` 目录）。旧单体工程 `mmd.blend`（旧位置 `Assets\mmd\` 目录，骨架 `lanruo_Apose_arm` + 网格 `lanruo_Apose_mesh`、动作 `侠客行-all_bone / _display / _facial`，30 fps / 1–7627 帧）已作废。

**自动化导出（推荐）**：`workflow/s02_model/adapters/mmd/export_mmd_from_blender.py` 一次跑完两条 UE 导入路线的素材 —— ① PMX + 骨骼/表情 VMD（MMD 插件路线）；② **修复好的模型 FBX + 从 VMD Action 烘焙的 FBX 动画**（UE 原生路线，Content Browser 直接 Import，不依赖 MMD 插件）。按模型分目录输出到 `MV/pro/lib/char/mmd/pmx/<模型>/<模型>-fbx/`（一个模型一个文件夹，内含该模型的 FBX / 贴图 / `ue_import_manifest.json`），自动修复失效贴图路径并复制贴图。UE 侧用 `workflow/s02_model/adapters/mmd/import_mmd_fbx.py` 读清单成套导入。FBX 侧还重建材质节点、排除 mmd_tools 辅助骨架/修改器、去掉 `_end` 骨、临时静音表情 driver 以保住表情动画。先跑 `--dry-run` 看计划；完整选项、修复项与 UE 导入步骤见 `workflow/s02_model/adapters/mmd/README.md` 和产物目录里的 `ue_import_manifest.json`。

**手动导出**（在 Blender 里）：
1. 选中模型（骨架 + 网格）→ `文件 → 导出 → Export PMX File (.pmx)` → 存到 `MV\pro\lib\char\mmd\pmx\<模型名>\`，贴图与 `.pmx` 同目录；`scale = 12.5`、`copy_textures_mode` 选复制
2. 选中骨架并设为活动对象、挂上 Action → `文件 → 导出 → Export VMD File (.vmd)` → 存到 `MV\pro\lib\char\mmd\vmd\<舞名>\`；`scale = 12.5` **必须与 PMX 一致**，`use_frame_range = True` 可裁到音乐长度
3. 相机 / 表情分别导成独立 `.vmd`；单帧姿态用 `Export VPD File (.vpd)`
4. 导出产物按 `Scripts/MV/workflow/s02_model/adapters/mmd/README.md` 的 UE 导入步骤（`import_mmd_fbx.py`）导入 Content Browser，再继续一键组装

> VMD 全长 254.2 s 比《彩虹节拍》214.2 s 长，导出时可裁；不裁 UE 侧 `align_length` 也会按音乐对齐。
> `Assets/mmd/pmx/` 现有模型：`LanRuo/`、`LanRuo-fbx/`、`LanYing/`、`iva/`（PMX 与贴图同目录）；`Assets/mmd/vmd/` 现有原始动作：`侠客行-all.vmd`、`侠客行 镜头.vmd` 及 Blender 导出的 `*_anim.fbx`。新导出建议另起名，别覆盖旧文件。

## MMD / FBX 工作流（A）要点
- 动画用离线重定向，不用运行时 RPFM：`CONFIG_MMD.CHAR_MESH` 与 `DANCE_ANIM` 必须同骨架；`ABP_POST` 可留 `None`。
- `ABP_POST` 仅在需要 MMD 骨骼修正/物理时配置；脚本只挂 PostProcess 槽位，不接管 `animation_mode`。
- 骨名体系差异：标准骨架 `左肩/左足`，Blender FBX 骨架 `肩_l/足_l`；`workflow/s04_anim/retarget/retarget_to_fbx_model.py` 自动翻译，建链失败会中止。
- **静止动画陷阱**：IKRetargeter 只有 source/target IKRig 而没有 retarget op 栈时，批量重定向会产出"骨架正确但全静止"的 AnimSequence。两个脚本都会 `add_default_ops()` + 逐链校验，并在报告里输出 `moving` 轨道数。
- 修正早期产物：`GASP_FULL=1 GASP_REGENERATE=1` 与 `RTG_TO_FBX_FULL=1 RTG_TO_FBX_REGENERATE=1`，`overwrite_existing_files=True` 原地覆盖，不产生 `_1` 副本。
- 旧动画（绑在具体模型骨架上）用 `workflow/s04_anim/retarget/retarget_m2u_to_vrm.py -Mode=Migrate` 迁到标准骨架。

## 原生工作流（B）要点
- `SOURCE_ANIMS` 填 UE 内置动作（挂在源骨架）；脚本先批量重定向到 `CHAR_MESH` 的骨架，再组装。
- 已备好 `IKRetargeter` 就填 `RTARGETER` 路径；否则脚本自动建 IK Rig + Retargeter
  （若重定向产出为空，需到编辑器为两侧 IK Rig 补骨链后重跑，一次性）。
- 重定向产物落在 `RETARGETED_PATH`，**幂等**（已存在则跳过）。

## 标签匹配自动装配层（Docs/AI动画工作流-UE.md）

输入一首 WAV（Suno 格式 song_analysis.json），输出自动装配的 MV 序列。四个模块共用同一套标签词表，匹配即按标签打分：

| 模块 | 作用 | 用法 |
|---|---|---|
| `contract/mv_tag_dictionary.csv` + `contract/mv_library.csv` | 统一标签词表（genre/mood/gender/energy/section/shot_type）+ 资产目录唯一数据源（7 类资产，每行 tags 用 `dim:val;` 分号分隔） | 新资产入库直接改 CSV，校验随 `mv_library_contract.py` |
| `contract/mv_library_contract.py` | 纯 Python 契约层：`load_tag_dictionary` / `load_library` / `validate_library`；dance 必填 native_bpm/beats_length | `python contract/mv_library_contract.py` 自检 |
| `pipelines/song/mv_song_analysis.py` | song_analysis.json 校验 + Suno 歌词结构标签 → sections 骨架（小节数/能量按默认值填，需人工复核） | `python pipelines/song/mv_song_analysis.py --json <path>`；`--from-suno "<歌词文本或歌词文件路径>" --id S001 --bpm 118 --out <path>` |
| `pipelines/song/mv_song_match.py` | 按文档规则打分（角色 gender 硬性、舞蹈倍率 0.85–1.15 淘汰、镜头按段落切换）→ selection.json | `python pipelines/song/mv_song_match.py --song <song_analysis.json> --library contract/mv_library.csv --out selection.json` |
| `ue/mv_assemble_sequence.py` | UE 编辑器内读 song_analysis + selection.json 自动生成 `SONG_<歌曲ID>`（实验性独立路径，不进 MV_Master + SEC_<段落> 渲染链；30fps 对齐工程契约；未接 step/finish 报告契约）：音频轨 / 主角动画轨 / CameraCut / fx·pp·light Subsequence；`bar_to_frame` 每切点独立计算 | 编辑器 Python：`sys.path.append(r"<工程>/Scripts/MV/ue")` 后 `import mv_assemble_sequence; mv_assemble_sequence.run(analysis_path, selection_path)`，或设 `MV_ASSEMBLE_DIR` 环境变量后无参调用 |

selection.json 生成后、装配前需人工确认角色/舞台/舞蹈选择（流程约定；代码侧 stage/pp/light 资产缺失直接 raise，dance 无候选降级为 note + 该段留空）。单测（覆盖契约层/匹配/装配三件套）：规范命令（套件健康度唯一依据，仓库根运行）`python -m unittest discover -s Scripts/MV/pipelines/tests -t Scripts/MV`；子集命令 `python -m unittest discover -s Scripts/MV/pipelines/tests -p "test_mv_*.py"` 仅用于调试，不作为套件健康度依据。

### 文档需求的覆盖豁免清单（2026-11-25 需求覆盖审计）

以下为 Docs/AI动画工作流-UE.md 要求、经审计确认**当前有意不实现**的条目，实现前请先更新本清单：

| 条目 | 文档位置 | 状态 |
|---|---|---|
| LoudnessNRT 能量归一化 | 1.2 | 豁免：energy 由 Suno 骨架默认值人工复核，不做响度分析 |
| OnsetNRT 真实重音 | 1.2 / 五 | 豁免：beats.py 优先用 sections.json 的 beats 网格，无网格时按 BPM 均匀网格近似 |
| 入库三标准踩点测试 | 3.2 | 豁免：由入库人踩点保证，契约层只查 native_bpm/beats_length 非空 |
| 舞蹈入库重定向流程对接 | 3.4 | 豁免：已有 Scripts/MV/acom 重定向脚本，未与本链登记 |
| 人工确认门禁 | 4 | 豁免：notes 提示，无流程钩子 |
| MetaHuman Body 组件特例 | 五 | 豁免：主角限定单一骨骼网格 |
| 舞蹈衔接重叠 6-12 帧 + Ease | 五 | 豁免：归人工精修（阶段 4） |
| 卡点关键帧（灯光/材质） | 五 | 豁免：尚无落地消费方；beats.trigger_frames 已就绪待接入 |
| Editor Utility Widget 面板 | 五 | 非 MVP |
| 口型三选一 / 变速歌曲速度表 | 八 | 豁免：纯舞蹈 MV 口径；BPM 恒定假设已在文档八记录 |
| s08_light 灯光预设 energy 区间为 1-10 旧口径 | 1.2/3.2 | 豁免：light_presets.json 区间属 Blender 侧存量链，改区间影响既有舞台；新管线（contract/shot_plan、suno_parse）已统一 1-5，两链对接前需重标定预设区间 |

## 辅助脚本
| 脚本 | 用途 |
|---|---|
| `workflow/s02_model/adapters/mmd/export_mmd_from_blender.py` | 无头批量导出 MMD 素材：PMX / 骨骼·表情 VMD + UE 向 FBX（修复模型 / 烘焙动画 / 导入清单 / 贴图修复与复制），**一个模型一个文件夹**，详见 `workflow/s02_model/adapters/mmd/README.md` |
| `workflow/s02_model/adapters/mmd/import_mmd_fbx.py` | UE 原生 FBX 导入：读 `<模型目录>/ue_import_manifest.json`，成套导入模型 FBX → `/Game/Characters/NPR/<模型名>/`、动画 FBX → `/Game/Characters/NPR/VMD/`（默认**新建** Skeleton，复用 511 骨标准骨架会报骨骼树合并失败），并验证骨骼 / 材质 / 贴图 / 动画骨架；报告 `<日期>/MMDFBXImport_result.txt` |
| `workflow/s04_anim/retarget/retarget_to_fbx_model.py` | 把 `Retargeted_GASP` 动画离线重定向到新 FBX 模型骨架：建 `IKR_FBX_lanruo_Apose`（6 条链，骨名自动 `左肩→肩_l` 翻译）+ `RTG_Standard_To_FBX_lanruo_Apose`（含 op 栈与链映射），产物 `/Game/Characters/Motions/Retargeted_GASP_To_FBX/`；默认 1 支样本，`RTG_TO_FBX_FULL=1` 全量；`RTG_TO_FBX_REGENERATE=1` 原地覆盖修正静止产物 |
| `pipelines/orchestration/setup_mv_project.py` | 搭建目录 / 舞台 / 相机 / 主序列（可重复运行，自动跳过已存在内容） |
| `workflow/s03_rig/setup_standard_rig.py` | 生成 MMD 标准骨架包（源：`/Game/Characters/NPR/LanRuo` → 目标：`/Game/Characters/Rig/MMD`；现行骨架包已生成，日常无需重跑） |
| `workflow/s04_anim/retarget/retarget_m2u_to_vrm.py` | M2U 动画 ↔ VRM4U 骨架：比对 / 批量重定向 / 迁移到标准骨架 |
| `workflow/s04_anim/import_gasp_animations.py` / `workflow/s04_anim/import_morro_motion.py` | 导入 UE 内置舞蹈动画（原生工作流素材） |
| `workflow/s04_anim/retarget/retarget_gasp_to_standard.py` | GASP 动画(Manny骨架) → MMD_Standard 骨架批量重定向，产物 `/Game/Characters/Motions/Retargeted_GASP/`。抽样默认 16 支；`GASP_FULL=1` 全量 1879 支（幂等可续跑，逐批只保存本批产物 + GC）；`GASP_REGENERATE=1` 原地重跑修正静止产物。RTG 会补默认 op 栈并逐链校验映射，报告末尾抽查 `moving` 轨道数 |
| `workflow/s04_anim/verify_gasp_retarget.py` | 校验重定向产物（骨架绑定 / 时长），全量报告 `RESULT: ok=1879 bad=0` |
| `workflow/s02_model/mpfb/mpfb_makeclothes_workflow.py` | **并列备选 PoC**：MPFB 2 + 内置 MakeClothes 角色/制衣试作（`--doctor` / `--probe` / `--build`），产物 `workflow/s02_model/mpfb/trial/`，不接 FBX / UE，详见 `workflow/s02_model/mpfb/README.md` |
| `vendor/cc5/export_cc5.py` | 经 `cc5-mcp-server` HTTP 桥（:5101）调 `export_fbx(UE5)`，把当前 CC5 角色导到 `Assets/CC5/<名>/<名>.fbx`；需 `CC5_BRIDGE_TOKEN`（≥32）、CC5 进程 `CC5_READ_ONLY=0` + `CC5_ALLOW_EXPERIMENTAL=1`；校验响应内层 `success` 与文件新鲜度 |
| `vendor/cc5/cc5_pipeline.py` | CC5 骨架归一化四步：FBX 进 CC → AccuRIG（人工确认，CC5 无 API）→ 统一导出 → UE commandlet 导入；`MV_UE_CMD` 可覆盖 UE 路径，`--allow-exec`（双端开关，CC5 进程也需 `CC5_ALLOW_EXEC=1`）/ `--assume-loaded` / `--assume-accu-rig` / `--skip-ue` / `--dry-run` / `--skip-doctor` 供自动化使用；动作前经 `ue.preflight.check_cache` 读 Blender 侧落盘报告（UE 不再启动 Blender），只有 `--dry-run` 跳过，`--skip-ue` 仍跑门禁 |
| `vendor/cc5/import_cc5.py` | UE commandlet 批量导入 `Assets/CC5/*` FBX 到 `/Game/CC5`，校验材质槽 / LOD / Skeleton，并校验多角色共用同一 Skeleton；报告 `<日期>/CC5Import_result.json`，文本日志 `<日期>/CC5Import_result.txt` |
| `vendor/cc5/cc5-mcp-server/` | vendored 社区 CC5 MCP Server：`cc5-plugin/`（★必需，CC5 内 Python/Qt 插件起 HTTP 桥 :5101 并调 RLPy）+ `src/`（○可选，Node/TS stdio ↔ HTTP 协议转换器）。插件用 `install-plugin.ps1` 装进 CC5 或 `start_bridge.py` 手动加载（二选一）；**纯 Python 客户端不需要 npm build**，详见 `vendor/cc5/README.md` 的调用链 |
| `ue/unpack_ue_pak.py` | 纯标准库解包未加密 UE `.pak`：`--pak <file> --list` 看索引、`--out <dir>` 解包；按 zlib 分块解压，用 `FPakEntry.Hash`（磁盘存放字节的 SHA1）逐条校验，输出目录写 `_pak_manifest.json`。用于 `Assets/blender/mv/role/FinalFantasy/最终幻想/` 的 FF7R Mod pak |
| `tools/` | 编辑器菜单注册（`_mv_editor_tools` 已迁 `ue/editor_tools.py`）与被 bat / 菜单点名的一次性驱动（如 `_camera_shots_editor.py`、`_bind_song_characters.py` 已迁 `pipelines/`）；日常不走这条路径 |
| `pipelines/wuwa/` | WuWa / ARP 无头链：`wuwapipe.py`（共享层 + 门禁）+ `wuwa_pipeline.py`（一键编排，`--routes` 打印路线状态）及其绑定/导出/重定向工具 |
| `workflow/s04_anim/verify_manny_deform.py`、`workflow/s02_model/collect_model_registry.py`、`workflow/s03_rig/inspect_ue5rig.py` | 形变验收 / 模型注册表证据采集 / 骨架探查（Blender 侧只读工具，原 `_debug/`） |

## 日志与中间文件（按日期分目录）

`mv_log.py` 是所有脚本共用的落盘工具：报告、探针输出、运行中间文本统一写到

```
Saved/MV/Log/<YYYYMMDD>/
```

日期目录按运行当天自动创建，不用每次运行前手动清理；定期把整个日期文件夹删掉即可。

- 主管线：`<日期>/MVPipe_MMD_result.txt`（日志前缀 `[MVPipe_MMD]`）、`<日期>/MVPipe_UE_result.txt`（`[MVPipe_UE]`）
- Blender 导出：`<日期>/MMDExport_result.txt`（`[MMDExport]`）；其余脚本/探针各写自己的 `*_result.txt` / `*_out.txt`
- CC5 导入：`<日期>/CC5Import_result.json`（`mv-report/v1` envelope；`import_cc5.py` 写，`cc5_pipeline.py` / `avatar_pipeline.py` 共用 `mv_report.read_report()` + `cc5_import_problems()` 判定，旧格式一律 `UNKNOWN`；当前落盘仍是 `ok_all=false` / 全 SKIP 的历史 FAIL 报告）、`<日期>/CC5Import_result.txt`（`[CC5Import]` 文本日志）
- 只读体检 / 备选试作：`<日期>/BlenderWorkflow_<HHMMSS>_<ms>.json`、`MPFB_<mode>_<HHMMSS>_<ms>.json`（`[WF]` / `[MPFB]`）
- MV 全流程：`<日期>/mv_full_check.json`（装配预检报告，现行 writer 写 `mv-report/v1` envelope）、`mv_full_<Mode>.log`（渲染日志）、`mv_full_frames/`（成片验收抽帧 PNG）
- 统一报告契约：`Scripts/MV/mv_report.py`（`--selftest` 20/20）。新报告 envelope 共 13 个字段（`schema`/`schema_version`/`generator`/`generated`/`generated_epoch`/`run_id`/`run_complete`/`full_coverage`/`verdict`/`counts`/`sources`/`payload`/`payload_sha256`），原子写；`--verify <path>` 逐项重算指纹与时序，`--doctor-report <path>` / `--latest-doctor-report <logroot> --run-start <epoch>` 校验 doctor 落盘报告。旧格式一律 `verdict=UNKNOWN` 拒绝。已知边界：无密钥指纹防不住「改完重签并对齐 mtime」，自证以 `KNOWN_LIMIT=True` 显式标注。
- 灯轨证据：`<日期>/_light_beats_done.json`（`mv-light-beats-done/v1`：每 SEC 的 `seq/saved_seq/count/asset/asset_mtime/log_epoch/verdict`）；旧 `_light_beats_done.txt` 是无证据兼容层，读取时标「本次未复验」并计入 FAIL。共享实现 `vendor/cc5/_light_beats_common.py`，两份 batch 不再各写一套解析。该 JSON 目前尚未由真实 UE commandlet 写过。
- 静态验收：`python Scripts/MV/verify_mv_pipeline.py` 默认 WARN 也阻断，只有 `MV_VERIFY_ALLOW_WARN=1` 才显式放行；2026-11-09 实跑基线 `FAIL=1 WARN=2 TOTAL=FAIL`（`MV/pro/lib/char/mmd/pmx/Fritia/Fritia-fbx/ue_import_manifest.json` 的 `fps=24.0`、子序列非空验收缺报告、`CC5Import_result.txt` 历史失败结论）为历史记录，不是 PASS；校验器现已扩到 10 节（0..9，含第 9 节标准配置契约），该基线仅作历史参考。
- 环境变量：`MV_LOG_DATE` 覆盖日期目录名，`MV_LOG_UNIQUE=1` 给文件名加 `HHMMSS` 前缀（每次运行留独立文件），`MV_LOG_ROOT` 覆盖根目录
- 命令行取路径：`python Scripts/MV/mv_log.py xxx.log`（`test_mcp_pcg_full.ps1` 用它对齐 Python 端与 PowerShell 端路径）
- UE commandlet 下 `Scripts/MV` 由 `Content/Python/init_unreal.py` 注入 `sys.path`，脚本里可直接 `from mv_log import report_path, write_report`

不属于日志、仍留在原目录的数据产物：`Assets/mmd/`（PMX / VMD / FBX / 贴图）、`Saved/MVRender`（PNG / MP4）、`Saved/Logs`（UE 引擎自身日志）。旧 `_debug/` 已拆为 `tools/`（编辑器菜单工具与一次性驱动）与 `Saved/MV/Log/<YYYYMMDD>/`（历史调试报告）；`workflow/s02_model/mpfb/trial/` 是 MPFB 并列备选试作的当前产物，均不接入日常运行。

# 短剧扩展 —— 把 MV 管线接到「仙侠短剧」数据链

## 定位

主干是音乐 MV 管线：Suno 段落 → 舞蹈动画 → GASP 重定向 → MV_Master → MRQ。
短剧多出「小说/剧本 → 分镜 → 三维资产匹配 → 口型 → 对白 TTS」几段数据准备；
本扩展只补这些**数据契约与适配层**，不改主干渲染链，也不静默替换主干入口。

短剧完整装配仍以主干 `ue/pipeline.py` 为唯一 UE 生产入口：
它只接受真实 handoff v1 + 主干 `sections.json`，不直接读本扩展的
`shot_assets.json` 或 `drama_plan.json`。

## 已落地（离线，可回归）

| 能力 | 实现 | 状态 |
|---|---|---|
| 分场契约 | `contract/drama_sections.py` | 校验、秒→帧、逐镜帧表、原子写盘；坏数据抛 `DramaError` |
| 资产索引/匹配 | `contract/drama_asset_catalog.py` | DuckDB 可选；缺 duckdb 自动落 JSON；扫描结果 `assets`/`id` 归一化 |
| 计划生成 | `pipelines/drama/drama_handoff.py` | 生成 `drama_plan.json`；有 `--audio` 时同时写主干 `sections.json` |
| 主干命令编排 | `pipelines/drama/drama_handoff.py assemble` | 校验 handoff v1 + sections 后打印/执行三步命令 |
| 单集编排 | `pipelines/drama/drama_episode_pipeline.py` | 按顺序拼装上游子命令，不复制实现 |
| 小说/剧本适配 | `workflow/s01_preprod/novel_adapters/novel_to_sections.py` | 支持 story-shot-agent / drama-skills 常见 JSON 形状 |
| 口型任务 | `workflow/s04_anim/lipsync/audio_to_lipsync.py` | 输出 `lipsync-manifest/v1`；缺 wav/角色显式失败 |
| 对白 TTS | `workflow/s12_post/tts_adapters/tts_client.py` | 可配置 HTTP 后端；CosyVoice 裸 PCM 自动补 WAV 头；`mock` 可离线写 wav + SRT |
| 阶段任务 | `workflow/drama/produce.py` | 把 `drama_plan.json` + `lipsync_manifest.json` 转成 d00/d04/d05/d06/d09 任务；单集编排在 lipsync 后调用 |
| 回归 | `pipelines/tests/test_drama_ext.py` | 22 个离线用例；随主干 432 个测试一起跑 |

## 数据契约与边界

- `drama_sections.json` 是短剧分场表：`title`、`fps`、`shots[]`；
  每镜含 `shot_id`、`location`、`characters`、`dialogue`、`duration_sec` 等。
  它**不是**主干 `sections.json`；两者帧率与字段不同。
- `shot_assets.json` 是 `drama_handoff.py make` 的输入：
  `{"shots": {shot_id: {"scene": {...}, "characters": [...]}}}`。
  旧平铺写法也接受，但新产物统一用 `shots` 包装。
- `drama_plan.json` 是逐镜计划（`drama-plan/v1`，固定 30fps），
  记录每镜 `start_frame`/`end_frame` 与场景/角色绑定。
  当前主干不消费它；多角色逐镜 UE 装配是待接入点。
- 主干 `sections.json` 由 `drama_handoff.py make --audio <整集音频>` 生成，
  满足 `contract/sections.py` 的 `song/audio/fps/sections` 校验（fps=30）。
- `lipsync_manifest.json` 是任务清单（`lipsync-manifest/v1`），
  不是已经烘焙好的 AnimSequence；真正烘焙由 MetaHuman Animator、
  NeuroSync Player 或 Audio2Face 链执行。
- TTS wav 与 lipsync 资产名统一用 `safe_shot_name(shot_id)`（`/`、`\` 等替换为 `_`），
  避免 `S/1` 被 TTS 写成 `S_1.wav` 而 lipsync 去找 `S/1.wav`；
  归一化后撞名由 `DramaScript.validate()` 拒绝。
- 台词为空或纯空白时 TTS 与 lipsync 都跳过；非法 `duration_sec`/`dialogue`
  直接报错，不再静默按 3 秒处理。
- `drama_handoff.py make` 先校验音频与 sections，再写 `drama_plan.json`；
  音频缺失不会留下半成品计划。

## 目录

```
Scripts/MV/
├─ contract/
│  ├─ drama_sections.py
│  └─ drama_asset_catalog.py
├─ pipelines/
│  ├─ drama_handoff.py
│  └─ drama_episode_pipeline.py
├─ workflow/
│  ├─ s01_preprod/novel_adapters/novel_to_sections.py
│  ├─ s04_anim/lipsync/audio_to_lipsync.py
│  ├─ s05_set/asset_match/scan_content_ue.py
│  └─ s12_post/tts_adapters/tts_client.py
├─ pipelines/tests/test_drama_ext.py
└─ vendor/VENDOR_MANIFEST.md
```

`vendor/VENDOR_MANIFEST.md` 只记录候选第三方项目与 clone 目标；
本仓库**没有**把重型 OSS 仓库或模型权重放进 `vendor/`。

## 端到端跑法

以下命令均在仓库根执行；`Saved/` 是运行产物，不要求预先存在。

1. 小说/剧本 JSON → 分场表（源帧率默认 24）：
   ```bash
   python Scripts/MV/workflow/s01_preprod/novel_adapters/novel_to_sections.py \
     --in Saved/MV/Drama/ep01/story.json \
     --out Saved/MV/Drama/ep01/drama_sections.json --fps 24
   ```

2. 在 UE 内扫描 Content（只读），再建目录并匹配：
   ```bash
   UnrealEditor-Cmd.exe VirtualStudio.uproject -run=pythonscript \
     -script="D:/Project/VirtualStudio/Scripts/MV/workflow/s05_set/asset_match/scan_content_ue.py"
   python Scripts/MV/contract/drama_asset_catalog.py build \
     --raw Saved/MV/Drama/ep01/content_scan_raw.json \
     --db Saved/MV/Drama/ep01/drama_assets.duckdb
   python Scripts/MV/contract/drama_asset_catalog.py match-script \
     --sections Saved/MV/Drama/ep01/drama_sections.json \
     --db Saved/MV/Drama/ep01/drama_assets.duckdb \
     --out Saved/MV/Drama/ep01/shot_assets.json
   ```
   没有 duckdb 时 `build` 会写 `drama_assets.duckdb.json`，
  后续 `--db` 仍传 `.duckdb` 路径，`open_catalog` 会自动回退。

3. 生成逐镜计划与主干段落表：
   ```bash
   python Scripts/MV/pipelines/drama/drama_handoff.py make \
     --shot-assets Saved/MV/Drama/ep01/shot_assets.json \
     --sections Saved/MV/Drama/ep01/drama_sections.json \
     --song-id ep01 --out-dir Saved/MV/Drama/ep01 \
     --audio Saved/MV/Drama/ep01/episode.wav
   ```

4. 对白 TTS（离线先用 mock 打通）与口型任务：
   ```bash
   python Scripts/MV/workflow/s12_post/tts_adapters/tts_client.py \
     --sections Saved/MV/Drama/ep01/drama_sections.json \
     --backend mock --out-dir Saved/MV/Drama/ep01/audio
   python Scripts/MV/workflow/s04_anim/lipsync/audio_to_lipsync.py \
     --sections Saved/MV/Drama/ep01/drama_sections.json \
     --wav-dir Saved/MV/Drama/ep01/audio \
     --out Saved/MV/Drama/ep01/lipsync_manifest.json
   ```

5. 准备真实 Blender→UE handoff v1 后，打印/执行主干命令：
   ```bash
   python Scripts/MV/pipelines/drama/drama_handoff.py assemble \
     --manifest <真实 handoff_manifest.json> \
     --sections Saved/MV/Drama/ep01/sections.json \
     --song-id ep01 --plan Saved/MV/Drama/ep01/drama_plan.json
   ```
   `assemble` 先校验 sections 与 handoff；确认无误再加 `--run`。
   三条命令依次是 `workflow/s01_preprod/handoff_verify.py`、`ue/pipeline.py`、`render_mv.py`。

也可以用单集编排器一次串起来：
```bash
python Scripts/MV/pipelines/drama/drama_episode_pipeline.py \
  --novel-agent-json Saved/MV/Drama/ep01/story.json \
  --scan-raw Saved/MV/Drama/ep01/content_scan_raw.json \
  --audio Saved/MV/Drama/ep01/episode.wav \
  --tts-mock --dry-run
```
去掉 `--dry-run` 才会执行；`--model-handoff` 必须在有 `--audio` 时使用。

## 开源项目怎么接

| 缺口 | 候选项目 | 接入方式 | 本仓库状态 |
|---|---|---|---|
| 小说/剧本 → 分镜 | story-shot-agent、drama-skills | 把它们的 JSON 交给 `novel_to_sections.py` 归一 | 适配器已写；未 vendor |
| 三维资产匹配 | DuckDB + 本地标签 | `scan_content_ue.py` 扫描；`drama_asset_catalog.py` 建库/打分 | 已实现；duckdb 可选 |
| 口型/面部 | MetaHuman Animator、NeuroSync、py_audio2face | 生成 `lipsync_manifest.json`；NeuroSync 可调本地 player | 清单已实现；真实服务未跑 |
| 对白 TTS | IndexTTS-2.5、CosyVoice3、Qwen3-TTS | `tts_client.py` 按 config 发 HTTP；CosyVoice 裸 PCM 自动补 WAV 头；mock 离线 | HTTP 适配已写；IndexTTS/Qwen3 需本地 shim 或 vLLM-Omni，真实服务未跑 |
| UE 内 LLM 驱动 | Unreal_mcp / EngineWire | 可选，直接调 UE 编辑器 | 未接入 |

许可与商用边界以各项目仓库的 `LICENSE` 和模型权重条款为准；
本仓库不复制其代码，也不声称已获得模型授权。

## 当前限制

- 未在真实 UE/Blender 中跑短剧装配、口型烘焙或最终渲染；
  `drama_plan.json` 的多角色逐镜消费方尚未实现。
- 主干 `ue/pipeline.py` 仍只认 handoff v1 + sections；短剧多角色绑定
  不能靠改 `shot_assets.json` 自动生效。
- TTS 官方接口不统一：IndexTTS 只有 CLI/WebUI（时长控制只在 Python API），
  Qwen3-TTS 走 vLLM-Omni/DashScope，CosyVoice FastAPI 返回 24k 裸 PCM；
  本适配器是可配置 HTTP shim，不是官方 server，真实字段/采样率仍需校准。
- lipsync 播放器参数需要按实际 NeuroSync/MetaHuman 版本校准；
  `pipelines/tests/test_drama_ext.py` 覆盖 TTS/lipsync/novel/handoff 的配置与失败语义、
  mock/裸 PCM 封 WAV；真实服务仍需联调校准。
- 未新增第三方依赖；`requests`、`duckdb` 都是可选依赖。

## 验证

```bash
python -m unittest discover -s Scripts/MV/pipelines/tests -t Scripts/MV
python Scripts/MV/pipelines/qa/verify_docs.py
python Scripts/MV/pipelines/qa/verify_iteration.py
pwsh -NoProfile -ExecutionPolicy Bypass -File Scripts/MV/verify_mv_full.ps1 -Mode Offline
```

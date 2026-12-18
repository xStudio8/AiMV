# 短剧扩展 A/B 执行步骤

A 段：UE 只读扫描 Content → 建资产目录 → 逐镜匹配。
B 段：匹配结果 → 逐镜计划 + 主干 sections → 真实 handoff v1 → 主干装配/渲染。

所有命令在仓库根 `D:/Project/VirtualStudio` 执行。`Saved/` 是运行产物，不要求预先存在。

## 依赖

- 必需：Python 3（主干既有环境）。
- 可选：`pip install duckdb`。不装时 `drama_asset_catalog.py build` 自动写
  `drama_assets.duckdb.json`，`open_catalog` 会回退读取。
- 可选：`requests`，仅真实 TTS HTTP 后端需要；`mock` 后端不需要。

## A. 扫描与匹配

**A1. 在 UE 内扫描（只读，不改资产）**

无头：
```bash
UnrealEditor-Cmd.exe VirtualStudio.uproject -run=pythonscript \
  -script="D:/Project/VirtualStudio/Scripts/MV/workflow/s05_set/asset_match/scan_content_ue.py"
```

产物：`Saved/MV/AssetCatalog/content_scan_raw.json`。

**A2. 建目录**

```bash
python Scripts/MV/contract/drama_asset_catalog.py build \
  --raw Saved/MV/AssetCatalog/content_scan_raw.json \
  --db Saved/MV/Drama/ep01/drama_assets.duckdb
```

**A3. 逐镜匹配**

先有 `drama_sections.json`（由 `novel_to_sections.py` 或手工提供）：
```bash
python Scripts/MV/contract/drama_asset_catalog.py match-script \
  --sections Saved/MV/Drama/ep01/drama_sections.json \
  --db Saved/MV/Drama/ep01/drama_assets.duckdb \
  --out Saved/MV/Drama/ep01/shot_assets.json
```

单条需求也可直接查：
```bash
python Scripts/MV/contract/drama_asset_catalog.py match \
  --db Saved/MV/Drama/ep01/drama_assets.duckdb \
  --type character --archetype 剑修 --mood 清冷 --top 3
```

## B. 计划 → 主干

**B1. `shot_assets.json` 形状**

```json
{
  "shots": {
    "S1": {
      "scene": {"asset_id": "/Game/...", "path": "/Game/..."},
      "characters": [{"name": "剑修", "asset_id": "/Game/...", "path": "/Game/..."}]
    }
  }
}
```

旧平铺写法（`{"S1": {...}}`）也接受；新产物统一用 `shots` 包装。
`asset_id` 缺失时，有 `path` 的条目可用 `path` 兜底。

**B2. 生成逐镜计划 + 主干 sections**

```bash
python Scripts/MV/pipelines/drama/drama_handoff.py make \
  --shot-assets Saved/MV/Drama/ep01/shot_assets.json \
  --sections Saved/MV/Drama/ep01/drama_sections.json \
  --song-id ep01 --out-dir Saved/MV/Drama/ep01 \
  --audio Saved/MV/Drama/ep01/episode.wav
```

产物：
- `drama_plan.json`：固定 30fps 的逐镜帧区间与绑定。
- `sections.json`：仅在给出 `--audio` 时生成，供主干 `ue/pipeline.py` 消费。

`make` **不会**伪造 handoff v1。模型/骨架/动画仍必须来自真实的
Blender→UE handoff 清单。

**B3. 校验 + 装配 + 渲染**

先只打印命令：
```bash
python Scripts/MV/pipelines/drama/drama_handoff.py assemble \
  --manifest <真实 handoff_manifest.json> \
  --sections Saved/MV/Drama/ep01/sections.json \
  --song-id ep01 --plan Saved/MV/Drama/ep01/drama_plan.json
```

确认后加 `--run`，依次执行：
1. `workflow/s01_preprod/handoff_verify.py`（handoff v1 校验）
2. `ue/pipeline.py --mode assemble`（主干 spawnable 装配 + 四机位）
3. `render_mv.py --mode full`（主干 MRQ → MP4）

## 总览

```
scan_content_ue.py → content_scan_raw.json
  → drama_asset_catalog build → drama_assets.duckdb(.json)
  → match-script → shot_assets.json
  → drama_handoff make → drama_plan.json + sections.json
  → drama_handoff assemble → handoff_verify → ue/pipeline assemble → MRQ
```

## 已验证 / 未验证

已验证（离线）：
- `pipelines/tests/test_drama_ext.py` 22 个用例通过；主干规范测试 `Ran 432 tests` / `OK`。
- 无 duckdb 时目录落 JSON 并可回退读取；匹配结果保留 `path`。
- TTS `mock` 可写合法 wav + SRT；缺 wav/角色时 lipsync 显式失败。

未验证：
- 真实 UE 短剧装配、口型烘焙、MRQ 出片。
- 真实 story-shot-agent / IndexTTS / NeuroSync 服务字段与音频格式。
- `drama_plan.json` 的多角色逐镜 UE 消费方（当前主干只吃 handoff v1 + sections）。

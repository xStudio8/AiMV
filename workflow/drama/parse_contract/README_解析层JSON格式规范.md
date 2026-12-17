<!-- doc-audit:skip -->
# 解析层最终 JSON 格式规范（shuohao-skills → IR）

> 适用：`VirtualStudio/AGENTS.md` 工作流管线的**解析层**（五个 Skill，只解析不生成视频）。
> 权威约束来源：`contract/episode.schema.json`（IR 唯一接口）、`contract/drama_front.py`（S01–S04 校验）、`workflow/drama/shuohao_adapter.py`（字段归一）。本规范不新造数据模型，只把既有约定写成确定的文件格式。

---

## 0. 一句话结论

解析层**最终产出 6 个 JSON 文件**，全部落在 `runs/<run_id>/`：

| # | 文件 | 来源 Skill | 作用 | 是否被下游消费 |
|---|---|---|---|---|
| 1 | `outline.json` | 小说改编大纲 | 主线/人物增删/反转/分集施工表/爽点表 | 是（ep 编号、set_id、char_id） |
| 2 | `characters.json` | 角色深度设定 | 角色主键、弧光三阶段、一致性锚点、声音 | 是（character_id、arc、voice） |
| 3 | `art_style.json` | 美术风格锚定 | 风格基调、场景/道具清单、跨集不变量 | 是（style_card、set_id、invariants） |
| 4 | `script.json` | 剧本撰写 | 两种视图：raw（原始稿）/ normalized（归一稿） | 是（归一稿→IR 的 goal/conflict/turn） |
| 5 | `storyboard.json` | 分镜切分导出 | ep→segments→cuts，运镜 H3 词表、时长 | 是（→IR shots 与帧轴） |
| 6 | `rights.json` | （前置 S01 契约，非五个 Skill） | 来源登记与授权范围 | 是（outline.source.rights_ref 指向它） |

> 归一后的 IR `episode.json`（`episode.schema.json`）属于**契约层**，不在解析层产物之列，但第 4/5 项会归一成它。

---

## 1. 数据流与归一链

```
小说
 ├─(S1 大纲)────────→ outline.json       ─┐
 ├─(S2 角色)────────→ characters.json    ─┤  ID 交叉对账（§3）
 ├─(S3 美术)────────→ art_style.json     ─┤
 ├─(S4 剧本)────────→ script.json(raw)   ─┤
 │                       │
 │                       └─ shuohao_adapter.adapt_script ─→ script.json(normalized)
 │                              └─ drama_front.validate_script（+bible 对账）
 └─(S5 分镜)────────→ storyboard.json
                            │
                            └─ shuohao_adapter.build_episode
                                   └─ validate_episode ─→ episode.json（IR）
```

**不变量**：归一属于 IR 契约层，只做字段翻译，**不编造剧情**。
- `goal/conflict/turn` 由 `hook/cliff/flow 末拍` 确定性派生（见 `adapt_script`）；
- 运镜由 `MOVEMENT_MAP` 映射，未知词 → `static` + WARN；
- `seconds × fps` 累加成连续帧轴 `cut_start/cut_end`（段间无空洞）。

---

## 2. 各文件格式概要

完整字段见 `schemas/*.schema.json`（draft 2020-12，与 `episode.schema.json` 同标准）。示例见 `examples/*.example.json`。

### 2.1 outline.json
- 顶层：`schema_version` `source` `title` `premise` `main_line` `characters_plan` `episodes` `payoff_table` `reusable_sets`。
- `source.rights_ref` → `rights.json` 相对路径；`source.source_hash` 与 rights 同值（64 位 hex）。
- `episodes[]` 必填 `ep/hook/goal/turn/cliff/target_seconds`；`ep` 是集号主键，贯穿 script/storyboard/episode_id。
- `main_line.keep/drop/merge` 记录删改；`payoff_table` 记录爽点 setup→payoff，防连续无回报。
- `characters_plan[].char_id` / `reusable_sets[].set_id` 受 §3 对账。

### 2.2 characters.json
- 顶层：`schema_version` `title` `characters[]` `relationships[]`。
- `characters[]` 必填 `character_id name arc appearance consistency_anchors voice`。
- `arc` 三阶段 `desire/obstacle/price`（**注意字段名是 price，不是 cost**），与 `drama_front.validate_bible` 一致。
- `character_id` 是全链角色主键；`script.dialogues[].speaker_id` 必须是它或 `VO`（画外音豁免）。
- `voice.voice_clone=true` 时，`rights.json` 必须有 `voice_clone_written_consent`。
- `consistency_anchors` ≥1：定妆照口径，防角色雷同/漂移（角色自测 355 项落点）。

### 2.3 art_style.json
- 顶层：`schema_version` `title` `style_card` `scenes[]` `props[]` `invariants[]`。
- `style_card` 必填 `genre/palette`，与 `bible.style_card` 同口径（缺则 validate_bible 警告）。
- `invariants` **≥5 条**（硬约束，与 `drama_front.validate_bible` 一致）。
- `scenes[].set_id` 与 outline.reusable_sets、storyboard.segments[].set 对账；`anchors` ≥1（场景锚点）。
- `props[].state_variants` 记道具状态（如断剑完整/碎裂），供跨集连续性检查。

### 2.4 script.json（两阶段视图，用 `stage` 区分）
- **raw**（`shuohao_adapter.adapt_script` 的输入）：
  - `source` `episodes[]{ep,hook,cliff,scenes[]}`；
  - `scenes[]{sceneId,characters,lighting,flow[]}`；
  - `flow[]` 节拍二选一：`{action}` 或 `{speaker,line}`；顺序决定台词 id。
- **normalized**（`drama_front.validate_script` 的输入）：
  - `title` `scenes[]{scene_id,slug,goal,conflict,turn,dialogues,action_lines,characters,tags}`；
  - `scene_id` 形如 `E01_S01`；`slug` 必须 `INT./EXT.` 开头；`dialogues[]{id,speaker_id,text}`。
- Fountain 人读稿另存 `script.fountain`，不进 JSON 契约。

### 2.5 storyboard.json
- 顶层 `schema_version` `source` `episodes[]`；`episodes[]{ep,segments[]}`。
- `segments[]`（段=一次生成任务，建议 ≤15s）：`id sceneIndex set cuts[]`。
- `cuts[]`（切=段内镜头）必填：`seconds size camera`；可选 `beats characters shot dialogue_ref reference_images`。
- `size` ∈ `wide/medium/close/extreme_close/over_shoulder` → 相机 label `MV_Cam_<size>`。
- `camera` 用 H3 官方词表（`Static Shot`/`Push In`/`Pan Right`…），枚举见 schema，映射见 `MOVEMENT_MAP`。

### 2.6 rights.json（既有契约，引用不重定义）
- 字段与 `drama_front.validate_rights` 一致：`source_name source_hash scope{adapt,commercial} status voice_clone`；
- `status ∈ cleared/conditional/blocked`；`conditional` 必须写 `remediation`；`blocked` 终止管线。

---

## 3. ID 引用契约（对账规则）

| 主键 | 定义处 | 引用处 | 规则 |
|---|---|---|---|
| `ep`（集号） | outline.episodes[].ep | script.episodes[].ep、storyboard.episodes[].ep、episode_id 派生 | 三处必须一致 |
| `character_id` | characters.characters[].character_id | outline.characters_plan、script.flow.speaker / dialogues.speaker_id、storyboard.cuts.characters | 必须已定义；`VO` 豁免 |
| `set_id` | art_style.scenes[].set_id | outline.reusable_sets、storyboard.segments[].set | 必须已定义 |
| `rights_ref` | outline.source.rights_ref | runs/.../rights.json | 路径须真实存在 |
| `dialogue_ref` | storyboard.cuts[].dialogue_ref | script(normalized).dialogues[].id | 台词落点对齐 TTS/口型 |
| `source` | script.source / storyboard.source | episode_id 派生 | 两者须一致，否则归一歧义 |

交叉对账由 `validate_parse_contract.py --examples` 自动检查。

---

## 4. 自测脚本

解析层每个产物都带自测，本目录提供统一入口：

```bash
# 仓库根（Scripts/MV）运行：形状 + 交叉引用 + 归一链一条龙
python workflow/drama/parse_contract/validate_parse_contract.py \
  --examples workflow/drama/parse_contract/examples
# 期望：PASS — 解析层 6 个格式示例校验通过，归一链可到 episode.schema
```

自测覆盖（对应 AGENTS.md「把时长超标/角色雷同/风格漂移拦在生成前」）：
- **结构**：必需字段、枚举、ID 正则；
- **一致性**：角色/场景/台词引用对账、invariants ≥5、锚点非空（防角色雷同与风格漂移）；
- **时长**：storyboard cut.seconds>0 → 帧轴连续，script.target_seconds 与 outline.target_seconds 可对账；
- **归一链**：复用 `drama_front.validate_script/validate_bible`、`shuohao_adapter.build_episode`、`validate_episode` 唯一事实源，确保格式真能走到 IR。

---

## 5. 目录清单

```
workflow/drama/parse_contract/
├── README_解析层JSON格式规范.md          ← 本文件
├── validate_parse_contract.py            ← 自测入口（纯标准库）
├── schemas/
│   ├── outline.schema.json
│   ├── characters.schema.json
│   ├── art_style.schema.json
│   ├── script.schema.json                （raw/normalized 两视图）
│   └── storyboard.schema.json
└── examples/                              《最后一班电梯》六件套
    ├── outline.example.json
    ├── characters.example.json
    ├── art_style.example.json
    ├── script_raw.example.json
    ├── script_normalized.example.json
    └── storyboard.example.json
```

> 注：`rights.json` / `episode.json` 格式分别以 `contract/drama_front.py` 与 `contract/episode.schema.json` 为准，本目录不复制其 schema，避免双源冲突。

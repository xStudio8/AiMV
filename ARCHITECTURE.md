# MV 管线架构设计文档（AI影视短剧 · 持续迭代版）

> 版本：1.0 ｜ 更新：2026-12-14 ｜ 依据：014~017 特性 + 课程方案（dr_UE_AI影视短剧）
> 定位：本文档是 `Scripts/MV` 管线的**顶层架构视图与迭代基线**，新特性按此架构增补，不推翻主干。

## 一、架构总览：四层流水线

```
┌────────────────────────────────────────────────────────────────┐
│ 创作层  小说/IP → S01权利 → S02圣经 → S03剧本 → S04分镜           │
│ （workflow/drama/front_chain.py，LLM 草稿经校验后签核）           │
└──────────────────────────┬─────────────────────────────────────┘
                           ▼ versioned IR（纯数据，可 diff/指纹）
┌────────────────────────────────────────────────────────────────┐
│ 契约层  episode.schema.json · episode_checks · drama_front      │
│ （唯一真相源；handoff 指纹链；UE 不反向依赖）                      │
└──────────────────────────┬─────────────────────────────────────┘
                           ▼ 校验通过的装配指令
┌──────────────────────────┬───────────────────┐
│ UE 执行层（哑执行器）      │  资产层            │
│ build_from_json 装配      │  asset_catalog.py  │
│ EpisodeRenderExecutor     │  四表+混合检索      │
└──────────────────────────┴───────────────────┘
                           ▼ PNG/EXR + envelope
┌────────────────────────────────────────────────────────────────┐
│ QA 交付层  verify_mv_pipeline 十级门禁 · qa/episode_contract     │
│ · asset_plan 缺口清单 · （017-E）EXR/响度/license_manifest       │
└────────────────────────────────────────────────────────────────┘
```

**三条铁律**（宪法）：
1. 契约层是唯一真相源：`contract/` 纯数据，禁止 import unreal/bpy、禁止网络调用
2. UE 执行层只翻译不决策：遇错即 fail，不自行纠错；LLM 不参与渲染期
3. 层间只通过 versioned IR 与 handoff 通信：AI 出错被挡在契约层，UE 崩溃可从 handoff 重放

## 二、目录结构与模块清单

```
Scripts/MV/
├─ mv_pipeline.py / render_mv.py / verify_mv_pipeline.py   公开入口（render_episode.bat 平行加入）
├─ contract/                          # 纯数据契约层（17 模块，禁 import unreal）
│  ├─ episode.schema.json             #   episode IR Schema（唯一接口）
│  ├─ episode.json                    #   契约实例（单一事实源）
│  ├─ episode_checks.py               #   契约校验（qa/解释器共用）
│  ├─ episode_render_inputs.py        #   渲染参数提取/校验 + episode_seq_path
│  ├─ drama_front.py                  #   前端创作链模型（rights/bible/script/分镜编译）
│  ├─ asset_catalog.py                #   资产四表（asset/tag/demand/lineage）+混合检索
│  ├─ handoff.py                      #   Blender→UE manifest（v1）
│  └─ ...（paths/sections/beats/shot_plan 等既有模块）
├─ workflow/
│  ├─ drama/front_chain.py            #   前端创作链影子运行 CLI（017-A）
│  ├─ drama/sample/                   #   影子样例（novel→四阶段→episode_front）
│  └─ s01_preprod ... s12_post        #   既有 12 阶段
├─ ue/
│  ├─ build_from_json.py              #   契约解释器（切镜/动画/变换/事件轨）
│  └─ stages/ pipeline.py render_mv.py
├─ Content/Python/episode_render_executor.py   # MRQ 无头执行器（016）
├─ render_episode.bat                 #   契约→无头渲染平行入口（016）
├─ workflow/s01_preprod/episode_contract.py             #   契约离线门禁（mv-report/v1）
├─ pipelines/runs/<run_id>/          #   影子运行不可变产物（IR/指纹）
└─ vendor/                            #   第三方只读参照（VENDOR_MANIFEST.md 登记许可）
```

## 三、关键数据流（已实机验证）

### 3.1 契约 → 装配 → 渲染（015/016 已闭环）

```
episode.json ──▶ build_from_json.py（-run=pythonscript）
                 │ 1. episode_checks 校验（遇错即 fail）
                 │ 2. 资产预检 + 骨架匹配（load_asset 注入）
                 │ 3. 逐 shot：Spawnable 相机/角色 + 动画/变换/事件轨 + CameraCut
                 │ 4. _verify_sequence 读回校验（bindings/cuts/重复/空洞）
                 ▼ determinism 重建（删旧建新，幂等）
             EP_<id> 序列 ──▶ render_episode.bat / render_mv.bat
                              ──▶ MRQ（-game 无头）──▶ PNG ──ffmpeg──▶ mp4
                              ──▶ MVRender_<id>_*.json envelope（verdict PASS）
```

### 3.2 前端创作链影子运行（017-A 已闭环）

```
novel.txt ─▶ S01 rights.json（blocked 即终止）
          ─▶ S02 story_bible.json（弧光/不变量≥5）
          ─▶ S03 script.json + script.fountain
          ─▶ S04 episode_front.json（编译进 episode.schema + 指纹）
          ─▶ S05 asset_plan.json（demand→matched/generate/blocked + 缺口清单）
```

样例：`python workflow/drama/sample/run_sample.py` → `pipelines/runs/sample/`
（episode_id=`DRAMA_fbed5ee0`，envelope PASS，可直接交 015 装配）

### 3.3 资产混合检索（017-B 已闭环）

规则硬过滤（license 非空 + commercial_ok 显式 true + kind 一致）→ 标签打分
（复用 drama_asset_catalog.score + 需求显式标签交集，中英文同义标签）→
matched / generate / blocked + 缺口清单。JSON 落盘，DuckDB 2.0.1 已装可作加速层。

## 四、验证体系（门禁矩阵）

| 层级 | 门禁 | 命令 | PASS 判据 |
| --- | --- | --- | --- |
| 0-global | 全部 Python 语法（vendor 已排除） | verify_mv_pipeline.py | 语法 0 错误 |
| 10-episode | 契约校验 + 样例合法性 | verify_mv_pipeline.py | episode.json 与 examples 全过 |
| 契约离线 | episode.schema 口径 | workflow/s01_preprod/episode_contract.py | VERDICT=PASS |
| 渲染回执 | MVRender envelope 新鲜 + PASS | render_*_bat 渲染后 | verdict=PASS |
| 单元 | mock 单测（无 UE） | unittest discover | 500 个，基线 6+5 既有失败 |
| 实机 | 三层链路 | sample/step1 渲染 | envelope PASS + mp4 |

## 五、迭代状态矩阵（版本演进）

| 特性 | 内容 | 状态 |
| --- | --- | --- |
| 015 | Episode IR 契约 + UE 解释器（切镜/动画/变换/事件轨） | ✅ 实机验证 |
| 016 | MRQ 无头执行器 + render_episode.bat | ✅ 实机验证（step1 + 整集 6426 帧） |
| 017-A | 前端创作链影子阶段（rights/bible/script/shots） | ✅ 影子验证 |
| 017-A+ | shuohao_adapter（shuohao JSON → IR 字段归一） | ✅ 影子验证 |
| 017-B | 资产四表目录 + 混合检索 + S05 匹配 | ✅ 影子验证 |
| 017-C | 互动 baked 双轨制（MV_BAKED=1 预编译关键帧） | ✅ 实机渲染验收（step4_baked：envelope PASS 90/90 帧） |
| 017-D | TTS audio-first + MetaHuman Animator 口型 | ⬜ **接口预留、暂缓部署**（delivery.py 的 tts_model/voice_authorized 字段已留位；TTS 部署方案候选见 vendor/VENDOR_MANIFEST.md） |
| 017-E | 交付升级（license_manifest/ai_disclosure/响度门禁） | ✅ 影子验证 |
| 017-F | handoff 指纹链（run_manifest 六阶段 parent_hash 链 + replay） | ✅ 影子验证 |

## 六、契约演进规则（保证持续迭代不破坏兼容）

1. **补丁版本**：只加可选字段（现行为不变）
2. **次版本**：可加枚举值，读取方必须忽略未知枚举并告警
3. **主版本**：写迁移脚本 `workflow/migrate_*.py`，旧 runs/ 目录永不改写
4. **字段口径**：episode_id/fps/resolution/map/shots 命名唯一出处为 `episode.schema.json`；序列路径派生唯一出处为 `episode_render_inputs.episode_seq_path`
5. **校验唯一事实源**：所有校验规则只在 `episode_checks.py` / `drama_front.py` / `episode_render_inputs.py` 实现，qa/解释器/单测只消费
6. **版本升级**：改契约前在分支跑 golden shot 回归（同 IR 同资产生成重渲，PSNR ≥ 45 dB）

## 七、已知边界与坑（变更前必读）

| 坑 | 处置 |
| --- | --- |
| `-game` 模式 EditorAssetLibrary 原生崩溃 | 执行器一律用 `unreal.load_asset` |
| uclass 实例属性不跨回调持久 | 跨回调状态放模块级 `STATE`（见 episode_render_executor.py） |
| SM6 缺 shader permutation | `UE_EXTRA=-sm5` 渲染 |
| Media Plate/Electra 解码崩溃 | `MV_DISABLE_MEDIA=1` 或渲染前停用媒体 |
| 5.8 动画轨 `Animation` 属性受保护 | 经 `section.params.animation` 赋值 |
| 变换轨通道序 | X=roll, Y=pitch, Z=yaw（CutsceneProvider 同款） |
| bat 是 CRLF + MSYS 路径转换 | 编辑后统一 CRLF；`/Game/...` 参数加 `MSYS_NO_PATHCONV=1` |
| **bash 直调 UE 的 `-script=D:/...` 被 MSYS 转成 `D:\d\Project`**（脚本静默找不到，EXIT=1 零输出） | **UE 调用统一走 pwsh 或 bat**，禁止 bash 直调带 `D:/` 路径参数；验收实锤：pwsh 方式装配/渲染全链 PASS（017-C） |
| 根目录 `vendor/` 与 `Scripts/MV/Saved/` | 门禁已排除 vendor；报告只写工程级 `Saved/MV/Log` |
| `.uproject` 编码 | 必须 UTF-8（曾因 UTF-16 导致 UBT 失败） |

## 八、新特性 SOP

1. `.specify` 建特性分支（create_new_feature.py）
2. spec.md（差距对照现状基线）→ plan.md（复用点/新模块/验证口径）→ tasks.md（可勾选）
3. 实现遵守：契约层纯数据、UE 只翻译、qa 并入 verify、mock 单测先行
4. 实机验收：最小闭环样例 → shadow 与既有链路 diff → 总门禁 TOTAL=PASS
5. 回写本文档：模块清单 / 数据流 / 迭代状态矩阵

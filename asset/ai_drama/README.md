# AI短剧两阶段管线 · 多剧多集方案

## 架构：解析层(阶段1) → 契约文件 → 渲染层(阶段2)

```
剧本/小说
   │  阶段1 解析层 (LLM/规则)
   ▼
┌───────────── 契约文件 (本仓库) ─────────────┐
│ workspace.json        顶层:跨剧清单+全局资产库+风格预设
│ library/characters/   角色母版+变体 (一致性锚点)
│ series/{id}/series.json        单剧:集清单+演员+风格
│   └── episodes/ep{ NN}/episode.json  单集:场/镜头+集间连续性
│ schemas/camera_language.json  镜头语言→多后端映射
└──────────────────────────────────────────────┘
   │  阶段2 渲染层 (UE5 / Blender / ...)
   ▼
render_manifest.json  可并行任务队列 → Sequencer/时间轴
```

## 多剧多集的 4 个核心机制

### 1. ID 命名：全局唯一 + 前缀即层级
```
sr001                剧
sr001_ep02           集
sr001_ep02_sc01      场
sr001_ep02_sc01_sh01 镜头
ch_xuehu             角色(全局母版)
ch_xuehu_v_injured   角色变体(只存diff)
```
集/场/镜头都带剧号，跨剧不撞 ID。

### 2. 角色一致性 = 母版(base锁定) + 变体(diff)
- `base` 含 `model_ref`+`seed`+外观，定稿后不动 → 第1集和第30集同一张脸
- 剧情变化(受伤/人形/狐形)走 `variants`，只存差异
- `_index.json` 的 `used_in` 反向索引：改母版可查影响范围

### 3. 集间连续性 continuity
每集 `continuity_state`：
- `inherited` ← 上一集 `outgoing`（角色形态/位置/伤势/关系）
- `outgoing` → 写回给下一集
- `continuity_from` 串成链路，渲染层据此摆初始状态

### 4. 增量渲染 (三层hash)
- 只对影响画面的字段(duration/camera/characters/action/dialogue)做 sha256
- **改备注/改旧hash不触发重渲；改机位/焦段才触发**
- `status`: parsing→rendering→rendered 驱动调度

## 可插拔渲染后端
`style_profiles` 挂不同后端：仙侠/历史/都市/军事→UE5，动漫(机甲)→Blender。
同一份镜头语言(`close_up`/`push_in`)经 `camera_language.json` 映射到各后端实现，换引擎不改分镜。

## 跨类型验证结果 (5类型)
| 类型 | 剧 | 后端 | 验证点 |
|---|---|---|---|
| 仙侠 | 雪山救狐 | UE5 | 母版+3变体、ep1→2→3连续性 |
| 历史 | 赤壁烽烟 | UE5 | 大远景/火攻、16:9 |
| 都市 | 深夜外卖 | UE5 | 手持雨夜、25fps |
| 军事 | 钢雨突击 | UE5 | 手持晃动/慢动作、低饱和 |
| 动漫 | 机甲学院 | Blender | 赛璐璐、跨后端镜头映射 |

## 运行验证
```bash
cd tools && python3 verify.py
```
输出：引用完整性校验 / 增量hash演示 / 渲染调度清单 / 跨类型镜头映射 / 连续性链路。

## 目录
```
workspace.json
library/characters/{_index, ch_*}.json
schemas/camera_language.json
series/sr00{1..5}/series.json
series/sr00{1..5}/episodes/ep0*/episode.json
tools/{core,verify}.py
render_manifest.json   (生成物)
```

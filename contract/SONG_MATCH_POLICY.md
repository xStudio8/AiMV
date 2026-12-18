# 歌曲匹配与舞美策略（权威说明）

本文件说明 `003-song-match-strategy` 落地后的策略边界与决策顺序。真正的机器可读事实源是 [`../asset/config/match_policy.json`](../asset/config/match_policy.json)；本文件只解释，不提供第二套默认值或权重。

## 1. 事实源边界

- 跨歌曲全局策略：`Scripts/MV/asset/config/match_policy.json`，schema `mv-match-policy/v1`。权重、硬过滤、默认回退、镜头/特效/灯光规则、trace 开关只在这里改。
- 逐歌参数：仍只在 `Scripts/MV/asset/config/<song_id>/`，见 [`../asset/config/README.md`](../asset/config/README.md)。不要把全局权重复制进某首歌目录。
- 程序校验：[`match_policy.py`](match_policy.py) 缺文件/字段/类型错误立即失败，错误消息带路径与字段名；代码内不回退旧权重。
- 公共打分：[`../mv_match.py`](../mv_match.py) 是唯一 `hit_score/score_entry/pick/pick_top` 实现；[`../pipelines/song/mv_song_match.py`](../pipelines/song/mv_song_match.py) 与 [`../tools/compose_mv_stage.py`](../tools/compose_mv_stage.py) 都调用它。

## 2. 决策顺序

1. **硬过滤**：角色按 `hard_filters.vocal` 与主唱性别一致；舞蹈节拍倍率必须在 `play_rate_min..play_rate_max`；段落按 `energy_min` 过滤；特效按 `rules.fx.energy_tolerance` 过滤。
2. **角色 / 舞台**：genre 与 mood 命中按 `weights.genre`、`weights.mood` 计分，字典序 tie-break；零分回退 `defaults.character` / `defaults.stage_level`，trace 记录 `fallback=True`。
3. **舞蹈**：节拍倍率与能量门槛先淘汰；energy 差值按 `weights.energy` 计分，genre 命中按 `weights.genre`；最近 4 段不重复，池空才允许重复。
4. **特效**：section 命中按 `weights.section`，mood 命中按 `weights.mood`；每段最多 `rules.fx.max_per_section` 个，零分则不写该段。
5. **调色 / PP**：mood 命中按 `weights.mood`；Chorus/Bridge 对上一段同预设扣分，鼓励换色。
6. **灯光**：`rules.light.sections` 把段落映射到 energy tier，再按 `weights.energy` 的差值与 `weights.mood` 的命中打分。
7. **镜头**：`rules.camera.sections` 给出每段的切分小节与机位序列；Bridge 从未用机位池挑选；未知段落走 `rules.camera.fallback`。
8. **trace / notes**：`trace=true` 时，`selection.json` 保持原键集合不变，命中原因、权重、回退原因写入 notes/报告，不塞进消费方 schema。

## 3. 只读分析命令

```bash
python Scripts/MV/workflow/s01_preprod/analyze_song_library.py --root MV/music --config-root Scripts/MV/asset/config --report Saved/MV/Log/<日期>/song_library_index.json
python Scripts/MV/pipelines/song/mv_song_match.py --song <song_analysis.json> --out <selection.json>
python Scripts/MV/workflow/s01_preprod/verify_song_bindings.py --config-root Scripts/MV/asset/config --report Saved/MV/Log/<日期>/song_binding_drift.json
python Scripts/MV/workflow/s01_preprod/verify_song_bindings.py --selftest-negative
```

索引只给 `broken_path`、`duplicate_candidate`、`rights_review` 提示，不修改音乐库；版权标记不是法律判断。对账只读，不自动选择“正确”来源。

## 4. 漂移处理流程

1. 运行 `workflow/s01_preprod/verify_song_bindings.py`，读取报告中的 `character`、`master_sequence`、`stage_map` 项。
2. `DRIFT` / `MISSING` 项按 `sources[].path` 找来源，逐项由人工确认；不要直接删文件或批量替换引用。
3. 确认后的逐歌值写回 `Scripts/MV/asset/config/<song_id>/`；全局权重仍只改 `asset/config/match_policy.json`。
4. 配置/策略改动后重跑规范测试、文档审计与总门禁，见 [`../../../.specify/specs/003-song-match-strategy/quickstart.md`](../../../.specify/specs/003-song-match-strategy/quickstart.md)。

## 5. 验证基线

真实仓库基线与证据见 [`../../../.specify/specs/003-song-match-strategy/evidence/baseline.md`](../../../.specify/specs/003-song-match-strategy/evidence/baseline.md)、[`../../../.specify/specs/003-song-match-strategy/evidence/us2.md`](../../../.specify/specs/003-song-match-strategy/evidence/us2.md)、[`../../../.specify/specs/003-song-match-strategy/evidence/us3.md`](../../../.specify/specs/003-song-match-strategy/evidence/us3.md)。任何策略调整都必须能在这三份证据的对应命令下复现。

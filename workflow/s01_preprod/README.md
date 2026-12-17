# workflow/s01_preprod · 前期：分镜 / 节奏 / 音乐对齐

把 Suno 歌曲结构翻译成 MV 段落时间轴（`sections.json`），供 `mv_pipeline_sections.py` 拼接 MV_Master。

## 模块职责

离线解析歌曲结构（Intro/Verse/Chorus/Bridge/Outro…）、探测 BPM、拆分剧情分镜，产出与 `contract/sections.py` 兼容的段落表与帧表。

## 关键文件与入口

- `suno_parse.py` — 离线结构解析；`python suno_parse.py <input> [--out] [--song] [--audio] [--duration] [--fps] [--bpm] [--transition-frames] [--rules] [--format lyrics|csv|json] [--check]`；写盘前始终调用 `contract.sections.validate`（energy 1-5），`--check` 额外打印帧表。
- `detect_bpm.py` — WAV BPM 探测；`python detect_bpm.py [--wav PATH] [--fps 30] [--apply --blend PATH]`。
- `shot_breakdown.py` — 剧情分镜拆分（纯 stdlib）；`python shot_breakdown.py`，模块级 `main()`。
- `dcc_breakdown.py` — Blender 侧段落拆分；`blender5.3 -b --factory-startup --python workflow/s01_preprod/dcc_breakdown.py`。
- `build.py` — UE 侧目录/段落表 helper（owner: `setup_mv_project.py`）：`make_folders` / `_find_sections_json` / `_load_section_cuts`。
- `examples/` — 4 首歌的段落表种子数据（无 .py）。

## 依赖与边界

- `build.py` import `unreal` + `workflow._runner.ue_helpers.log` + 动态 `from mv_sections import load, validate, to_frames`。
- `suno_parse.py` import `contract.sections`（写盘前校验，energy 1-5）；`dcc_breakdown.py` import `mv_dcc_core.SHOTS`；`detect_bpm.py`/`shot_breakdown.py` 纯 stdlib。
- **阶段之间不互相 import**；本阶段未 import 任何其他 sNN 阶段。

## 已知限制

- 无 `steps.py`，未接入 `_runner` 四动作调度。
- `detect_bpm.py` / `shot_breakdown.py` 的源/输出路径为硬编码 D: 盘常量。
- `suno_parse.py` 的 `generate_beats`/`attach_beats` 标注为 P1-2 节拍级卡点数据源。

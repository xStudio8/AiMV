# workflow/s01_preprod/examples · 前期阶段种子数据

示例/种子数据：4 首歌的段落表。只作源数据，不写 UE 资产。

## 模块职责

给 `suno_parse.py` / `mv_sections` 提供可直接读取的段落表与歌词样例，便于离线校验帧表。

## 关键文件与入口

- `sections.json` — 《彩虹节拍》段落表（已验证 214.2s/7 段，总 6426 帧）。
- `彩虹节拍.lyrics` / `no_timestamps.lyrics` — Suno 歌词文本（带/不带时间戳），`suno_parse.py` 的 lyrics 输入样例。
- `structure.csv` — DAW 导出的 `Label,Start,End` 段落表样例。
- `最初的翅膀.json` / `青云之恋.json` / `秦王破阵歌.json` — 其余 3 首歌的段落表。
- 无 .py 文件、无入口。

## 依赖与边界

- 纯数据，被 `suno_parse.py` / `mv_sections` 读取；不 import 任何模块，不写 UE 资产。
- **阶段之间不互相 import**。

## 已知限制

- 仅作样例；实际制作以 `Assets/MV/<歌名>/sections.json` 为准。

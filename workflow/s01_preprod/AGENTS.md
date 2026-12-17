# s01_preprod — 准备阶段

## 职责
自动选题 → 写词 → Suno 出歌 → 音频解析 → 输出 `suno_style.json`

## 输入
- 榜单数据 / 风格种子（配置文件或 API）

## 输出
- `suno_style.json`（全链路唯一数据源，产出后只读）
- 音频文件（WAV/MP3）

## 子模块
| 文件 | 单一功能 |
|---|---|
| `auto_topic.py` | 从榜单/种子选题打分，输出主题 |
| `lyric_writer.py` | 根据主题生成歌词文本 |
| `suno_generator.py` | 调用 Suno API 出歌，返回音频路径 |
| `audio_parse.py` | 分离人声伴奏、提 BPM/拍点、切结构、对齐歌词时间戳，输出 JSON |
| `suno_style_from_sections.py` | sections.json + WAV → `suno_style.json` 的 `sections[].energy`（音频实测，失败回退 light） |

## sections[].energy 来源（数据驱动）
- 默认探测 `Content/MV/Music/彩虹节拍音频.wav`；`--audio PATH` 可覆盖。WAV 缺失或解码失败 → 打 WARN 并回退 light 代理（cold/neutral/warm = 0.3/0.5/0.85），不中断。
- 复用 `acom/analyze_audio.py` 思路：ffmpeg 降采样 100Hz mono → 0.5s RMS 曲线，按 `sections.json` 的 start/end 取窗均值，相对峰值归一化到 0..1。段间差异过小时仍用峰值归一化，输出标注 `(flat, peak-normalized)`。
- 落盘写 `energy_source`：`audio:<文件名>` 或 `light_proxy`。`--check PATH` 只自检不写盘。
- 重复运行整体替换 `sections[]`（不追加），保留 song_id/title/lyrics/mood_curve/style_tags；写盘前后 selfcheck，歌名必须与 `sections.json` 一致。

## suno_style.json 字段
```json
{
  "song_id": "string",
  "bpm": "number",
  "beat_grid": ["number"],
  "structure": [{"section": "verse|chorus|bridge|outro", "start_sec": "number", "end_sec": "number"}],
  "lyrics": [{"text": "string", "start_sec": "number", "end_sec": "number"}],
  "energy_curve": [{"time_sec": "number", "intensity": "number 0-1"}],
  "beat_hits": ["number"],
  "style_tags": ["string"],
  "suno_prompt": "string"
}
```

## 约束
- 人工仅听审，不编辑任何文件
- JSON 产出后不可被任何阶段修改
- 解析失败 → 回退重新出歌，不手动修补 JSON

## 验收
- [ ] JSON 字段完整，下游可直接 import
- [ ] 用 suno_prompt 回 Suno 重生一版，风格接近原曲

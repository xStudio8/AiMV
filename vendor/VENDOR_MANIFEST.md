# vendor 清单 —— 补缺口用的第三方开源项目

按主干规则：vendor/ 只放**原样第三方代码**（只读不改）；要改的适配逻辑放各 workflow adapter。
本仓库当前没有把下列仓库或模型权重放进 vendor/；本清单是候选与接入边界，不是已 vendoring 声明。

## 已 vendoring 批次

### `vendor/one-stop/`（2026-12-14，来源 Course/ai-video/opensource）

定位：**只读设计参照**——对照 017-A 前端创作链（剧本拆解/分镜表/资产一致性）做数据模型与交互设计参考。
全部**不进 import 路径、不进渲染链、不复制任何代码段进主干**（引逻辑先核许可证）。

| 目录 | 许可证（以 LICENSE 文件实测） | 边界 |
|---|---|---|
| Jellyfish-main | Apache-2.0 | 017-A �选参照：剧本拆解→分镜→一致性资产库 |
| aid-studio-main | MIT | 漫剧工作台流程参照 |
| ai-fusion-video-main | MIT | 分集剧本/分镜/ComfyUI 接入参照 |
| alibaba-lumenx-main | MIT | 生成编排参照 |
| dsh-agnes-studio-main | MIT | 工作台参照 |
| LocalMiniDrama-main | MIT | 本地优先工作台/分镜表导出参照 |
| TapCanvas-main | MIT | 工作台参照 |
| Toonflow-app-develop / toonflow-2.0-master | MIT / 未核验 | 工作台参照（2.0-master 无 LICENSE，勿复制代码段） |
| VideoClaw-main | MIT | 多智能体/场记状态库参照（017-A 连续性设计） |
| aigc-film-studio-main | MIT | 薄壳项目（26 文件） |
| **moyin-creator-main / Toonflow-app-master** | **AGPL** | 传染性许可：代码段禁止拷入主干（MIT/Apache 文件也会被污染） |
| **dramaclaw-main / waoowaoo-main** | **Elastic License 2.0** | 源码可见但非 OSI 开源，且禁止做成托管服务 |
| **huobao-drama-master** | **CC BY-NC-SA 4.0** | **非商用**：仅供设计参照，禁止用于任何商用产出 |
| **MiaoMuse-main / media/** | 无 LICENSE | 默认保留所有权利：只读浏览，禁止复制内容 |
| dramaclaw-skills-main | 未核验 | skills 集，使用前核 LICENSE |
| aid-studio-main.zip | — | 与目录重复，建议删除 |

> 通用红线：以上全部**不进 CI/渲染机**；任何代码段引用前先对照本表许可；AGPL/无许可目录禁止复制代码。

## 候选与接入边界（未 vendoring）

| 缺口 | 仓库 | clone 到 | 许可 | 用途/边界 |
|---|---|---|---|---|
| 剧本分镜 | https://github.com/neopen/story-shot-agent | `vendor/story-shot-agent` | Apache-2.0 | 小说/剧本→分镜+提示词，MCP/REST |
| 剧本技能 | https://github.com/zenstory-ai/drama-skills | `vendor/drama-skills` | MIT | Claude Code/Codex 分镜技能 |
| 口型(训练) | https://github.com/0ZXJ1120/NeuroSync_Trainer_Lite | `vendor/neurosync` | MIT（年营收 <$1M）/ 商业授权（≥$1M） | 仅训练器；推理是独立 Local API/Player |
| A2F封装 | https://github.com/SocAIty/py_audio2face | `vendor/py_audio2face` | GPL-3.0 | 包装 NVIDIA Audio2Face；需已授权安装 |
| TTS | https://github.com/index-tts/index-tts | `vendor/index-tts` | Bilibili 自定义（非 MIT；年营收 ≥¥10 亿或 MAU ≥1 亿需商业授权） | IndexTTS-2.5；官方只有 CLI/WebUI，无 FastAPI |
| TTS | https://github.com/FunAudioLLM/CosyVoice | `vendor/cosyvoice` | Apache-2.0 | CosyVoice3；FastAPI 返回 24k 无头 PCM |
| TTS | https://github.com/QwenLM/Qwen3-TTS | `vendor/qwen3-tts` | Apache-2.0 | Qwen3-TTS；走 vLLM-Omni / DashScope |
| UE-MCP | https://github.com/ChiR24/Unreal_mcp | `vendor/Unreal_mcp` | 见仓库（未独立核验） | LLM 驱动 Sequencer/MRQ |

批量拉取（按需取消注释）：
```bash
# cd Scripts/MV/vendor
# git clone https://github.com/neopen/story-shot-agent
# git clone https://github.com/zenstory-ai/drama-skills
# git clone https://github.com/0ZXJ1120/NeuroSync_Trainer_Lite neurosync
# git clone https://github.com/SocAIty/py_audio2face
# git clone https://github.com/index-tts/index-tts
# git clone https://github.com/FunAudioLLM/CosyVoice cosyvoice
# git clone https://github.com/QwenLM/Qwen3-TTS qwen3-tts
# git clone https://github.com/ChiR24/Unreal_mcp
```

许可与接入提醒（分层看）：
- 工具代码许可 ≠ 模型权重许可 ≠ 生成物权利。
- IndexTTS **不是 MIT**；IndexTTS / NeuroSync 有营收/MAU 阈值；py_audio2face 是 GPL-3.0。
- IndexTTS 官方没有 REST server，时长控制只在 Python API/WebUI；Qwen3-TTS 官方 REST 走 vLLM-Omni/DashScope；CosyVoice 官方 FastAPI 返回 24k 无头 PCM（`tts_client.py` 对 cosyvoice 默认补 WAV 头）。
- NeuroSync 原 AnimaVR 仓库已 404；训练器用 `0ZXJ1120`，推理是独立的 Local API/Player，单独 clone trainer 不能完成口型烘焙。
- MetaHuman / Quixel / Paragon 资产：UE EULA 内免费商用。
- TTS/克隆：只用合成音色或书面授权音色，禁未授权真人音色克隆。

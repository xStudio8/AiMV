# tests/contract

## 模块职责

契约层单测：handoff 清单、sections 帧表、角色预设的校验与往返。只验证契约数据本身，不验证 UE 侧导入效果。

## 关键文件与入口

- `test_handoff.py` — `HandoffModel` 构造、`write_manifest`/`load_manifest` 往返、`validate_handoff` 校验（版本、mesh / skeleton 路径、贴图、morph 等），用 `tempfile` 沙盒。
- `test_sections.py` — `contract.sections` 的 `validate`（段落 id / 时间重叠 / fps / bpm / transition_frames）与 `contract.paths` 的路径派生。
- `test_character_preset.py` — 四首歌真实预设种子校验 + `CharacterPreset` 的 write/load 往返与 `PresetError` 分支，用 `tempfile`。
- `test_standards.py` — 标准契约：配置加载、格式校验、源码比对与篡改拒绝。

## 依赖与边界

只 import `contract.*`（纯数据契约，不 import `unreal` / `bpy`）；写盘测试用 `tempfile.TemporaryDirectory`，不碰真实资产。

## 已知限制

- `test_character_preset.py` 读 `config/character_presets/` 下四首歌的真实 JSON，种子文件缺失 / 改名会失败。
- 不验证 UE 侧实际导入效果，只验证契约数据本身。

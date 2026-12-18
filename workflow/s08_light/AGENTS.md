# s08_light — 光影阶段

## 职责
场景打光与光影调整。

## 输入
- 场景（s05 / s06 / s07 输出）
- `suno_style.json` 的 `energy_curve`（情绪 → 光强/色温）

## 输出
- 灯光配置（UE 灯光 Actor / 参数）

## 子模块
| 文件 | 单一功能 |
|---|---|
| `steps.py` | 阶段四动作注册入口 |
| `build.py` | UE 段落灯光/后处理写入 |
| `three_point_light.py` | 兼容层，转发共享 `tools/dcc_blender/lighting.py` |
| `relight_all_stages.py` | 全阶段三点光重渲样张 |

共享实现：`Scripts/MV/tools/dcc_blender/lighting.py` 提供 `add_three_point` / `add_three_point_group` / `brighten_materials`；s05、s09、s11 等历史调用方仍可经 `three_point_light.py` 使用。

## 约束
- 依据 JSON 情绪调光，不凭感觉
- 不负责调色（s10）、PostProcess（s11）
- 不 import 其他阶段；跨阶段共享原语放 `tools/dcc_blender/`

## 验收
- [ ] 灯光预览符合情绪曲线
- [ ] `python -m unittest discover -s Scripts/MV/pipelines/tests -t Scripts/MV` 通过


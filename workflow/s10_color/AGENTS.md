# s10_color — 调色阶段

## 职责
UE PostProcess 的调色部分：产出 LUT 或颜色参数，**不写渲染设置**

## 输入
- `sections.json` 的 `light`（cold/neutral/warm），等价于 `suno_style.json` 的情绪曲线
- 渲染预览帧（可选）

## 输出
- `Saved/MV/color_grade.json`（schema `mv-color-grade/v1`）
- 颜色参数由 s11 的 S11-2 统一写入 UE PostProcessVolume

## 子模块
| 文件 | 单一功能 |
|---|---|
| `colorist.py` | 依据情绪曲线生成颜色参数档（当前无 LUT 贴图） |

## 约束
- 只写调色属性：white_temp / white_tint / color_saturation / color_contrast / color_gain / scene_color_tint / film_slope
- 不改曝光（s08 独占）、不改 bloom/DOF/AO/SSR（s11 独占）
- 不直接写 UE 资产

## 验收
- [ ] `color_grade.json` 存在且 `settings` 与主调一致
- [ ] 写入 UE 后预览帧色调符合情绪曲线

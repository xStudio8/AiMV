# _ue_tools — UE 自动化工具（支撑目录）

## 职责
UE 编辑器优化脚本，供 s11 等阶段调用；不进入主流程调度。

## 子模块
| 文件 | 单一功能 |
|---|---|
| `config_pp.py` | 把 `Saved/MV/pp_settings.json` 写入关卡里的 `MV_PostProcess`（unbound PPV）并保存关卡 |

## 关键接口
- `config_pp.apply(settings_dict, save=True)` → `(applied, skipped, saved)`
- `config_pp.read_back(keys)` → `(当前值, 是否新建了 Volume)`
- `config_pp.apply_file()` → 读 `pp_settings.json` 的 `merged` 段并写入

## 约束
- 不直接进入主流程调度；由 s11 的 `steps.py::S11-2` 调用。
- 参数由 s11 的 `pp_config.py` 产出（`suno_style.json` + s10 `color_grade.json` → `pp_settings.json`）。
- 只写 JSON 里列出的属性；不碰 s08 独占的曝光/EV。
- 写入后必须保存关卡：MRQ 是独立进程从磁盘加载 .umap，未保存的 PPV 不会出现。
- 场景必须是出片地图 `/Game/MV/Maps/MV_Stage`（`--scene stage`）。

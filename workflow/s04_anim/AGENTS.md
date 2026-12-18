# s04_anim — 动画阶段

## 职责
角色动画阶段：C2 骨架一致性校验/校正/修复，GASP/MorroMotion 动画导入，以及 GASP 到标准/模型/MetaHuman 骨架的离线重定向入口。

## 输入
- s03 输出的绑定角色与动画资产
- `Scripts/MV/asset/config/<song_id>/anim_seq.json`（`seq` / `anim_fbx`）
- 可选 `Scripts/MV/asset/config/<song_id>/rig_report.json`
- 磁盘来源：`ASSETS/Animation/GASP/Animations`、`CONTENT/MorroMotion/Source`；可用 `GASP_SRC_ROOT` / `MORRO_SRC_DIR` 覆盖

## 输出
- `/Game/Animations/GASP/Animations/<分类>/...`
- `/Game/MorroMotion/Animations/Source/...`
- `/Game/Characters/Motions/Retargeted_GASP*`
- `Saved/MV/Log/<日期>/s04_anim/` 下的导入/绑定/重定向报告

## 关键文件
| 文件 | 单一功能 |
|---|---|
| `steps.py` | C2 `validate/inspect/correct/fix`：校验动画轨骨架与模型骨架一致 |
| `build.py` | 同骨架源动画重定向的 step 入口 |
| `dcc_anim.py` | Blender 侧逐镜头表演装配 |
| `import_gasp_animations.py` | 批量导入 GASP FBX，绑定 Manny 骨架 |
| `import_morro_motion.py` | 导入 MorroMotion FBX，绑定包内 Mannequin 骨架 |
| `mv_03_anim_standard.py` | Blender 动画库清单、NLA 与节拍标记，产物写 `Saved/MV` |
| `bind_all_chars.py` | 批量创建角色 BP 并绑定 Mesh/AnimClass/SingleNode |
| `verify_char_bind.py` | 回读绑定报告并核对 BP 结果 |
| `retarget/` | GASP 到标准/模型/MetaHuman 骨架的重定向实现 |

`debug/`、`retarget/retarget_debug/` 是历史一次性探针，不属于现役入口。

## 路径与失败语义
- C2 序列解析顺序：`args.seq` → `asset/config/<song>/anim_seq.json.seq` → 非空 `MV_SEQ` → 显式 FAIL；不跨歌曲回退。
- C2 `fix` 的 FBX：`args.anim-fbx` → `anim_seq.json.anim_fbx` → FAIL；目标动画目录由模型网格目录派生，也可用 `--anim-dir` 覆盖。
- 导入器源目录缺失或 0 个 FBX 时非零退出，不写“成功”报告。
- `mv_03` 的默认 `ANIM_DIR` / `MOTION` 从 `ASSETS` 派生，`OUT_DIR` 从 `SAVED_MV` 派生；支持 `--anim-dir` / `--motion` / `--out-dir`。
- Metahuman 重定向报告写 `Saved/MV/Log/<日期>/s04_anim/retarget_gasp_to_metahuman.out`，不再写源码目录。

## 约束
- 阶段之间不互相 import；跨阶段编排放 `pipelines/`。
- C2 只校验动画轨骨架与模型骨架是否一致；根位移（root motion）尚未实现，文档与报告不得声称已检查。
- 不调镜头（属 s09），不重建角色。
- 人工闸门：s01 听审、s02 换装确认、s09 锁镜头。

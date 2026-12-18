# workflow/s04_anim · 角色动画

舞蹈/表情动画装配、GASP/MorroMotion FBX 导入、源动画重定向入口，以及 C2「骨架与动画一致性」校验/校正/修复。

## 模块职责

把舞蹈/表情动画装配到角色，导入 GASP/MorroMotion 动画库，提供源动画重定向入口，并校验动画轨骨架与模型骨架一致。

## 关键文件与入口

| 文件 | 作用 |
|---|---|
| `steps.py` | C2 四动作 `validate/inspect/correct/fix`；`scene="chuying"` |
| `build.py` | 同骨架源动画重定向的 step 入口 |
| `dcc_anim.py` | Blender 逐镜头表演装配 |
| `import_gasp_animations.py` | 导入 GASP FBX，绑定 Manny 骨架 |
| `import_morro_motion.py` | 导入 MorroMotion FBX，绑定 Mannequin 骨架 |
| `mv_03_anim_standard.py` | Blender 动画库清单、NLA、节拍标记与审计 |
| `bind_all_chars.py` | 批量创建角色 BP，绑定 Mesh / AnimClass / SingleNode |
| `verify_char_bind.py` | 回读绑定报告，核对 BP 结果 |
| `retarget/` | GASP → 标准 / 模型 / MetaHuman 骨架的重定向实现 |

`debug/` 与 `retarget/retarget_debug/` 是历史探针，不属于现役入口。

## C2：骨架与动画一致性

`steps.py` 只校验**动画轨绑定的骨架是否与模型骨架一致**。根位移（root motion）尚未实现，报告和校验不得声称已检查。

序列路径按以下顺序解析，缺一项就继续下一项，全部缺失即显式 FAIL：

1. CLI `--args` 里的 `seq`
2. `Scripts/MV/asset/config/<song_id>/anim_seq.json` 的 `seq`
3. 非空环境变量 `MV_SEQ`
4. 没有可解析路径 → `FAIL`，不跨歌曲回退

`fix` 需要舞蹈 FBX：

1. CLI `anim-fbx`
2. `anim_seq.json` 的 `anim_fbx`
3. 仍缺失 → `FAIL`

目标动画目录从模型网格的包目录派生（`<模型目录>/Animations`），可用 `--anim-dir` 覆盖。缺序列、缺 FBX、找不到模型网格或模型骨架时都不做假绑定。

## 导入 GASP / MorroMotion

两个导入器都从 `contract.paths` 派生磁盘源目录，不使用本机盘符。源目录缺失或没有 FBX 时非零退出，避免 0 个导入却报成功。

```bash
MSYS_NO_PATHCONV=1 MSYS2_ARG_CONV_EXCL="*" \
  "<UE_ROOT>/Engine/Binaries/Win64/UnrealEditor-Cmd.exe" \
  "<uproject>" -run=pythonscript \
  -script="<本文件>" -stdout -unattended -nosplash -nullrhi
```

- `import_gasp_animations.py`：源目录 `ASSETS/Animation/GASP/Animations`，可用 `GASP_SRC_ROOT` 覆盖；固定绑定候选 Manny 骨架，`GASP_SKELETON` 可显式指定；`TEST=1` 只导入前 2 个。
- `import_morro_motion.py`：源目录 `CONTENT/MorroMotion/Source`，可用 `MORRO_SRC_DIR` 覆盖；骨架加载失败、源目录缺失或 0 FBX 都立即失败；`TEST=1` 只导入前 2 个。

## Blender 动画标准化

```bash
blender5.3 -b --factory-startup --python "<本文件>" -- \
  [--anim-dir <路径>] [--motion <路径>] [--out-dir <路径>]
```

默认值：

- `ANIM_DIR`：`ASSETS/mv/workflow/04_Anim/CH_SK_Natasha_Baseball_Idle/Animations`
- `MOTION`：`ANIM_DIR` 下的 `MV_03_Animation_Natasha.blend`
- `OUT_DIR`：`Saved/MV/Log/<日期>/s04_anim`

CLI 覆盖优先。`ANIM_DIR` 不存在或 `MOTION` 不是文件时返回非零，不创建空索引；`action_library.json` 与 `mv_03_anim_audit.json` 都写到 `OUT_DIR`。

## 绑定与报告

- `bind_all_chars.py`：报告 `Saved/MV/Log/<日期>/s04_anim/character_bind_report.txt`；模块导入不扫描资产，入口由 `main()` 执行。
- `verify_char_bind.py`：读取上一步报告，写出 `character_bind_verify.txt`；报告缺失时返回 1 并给出路径。
- `retarget_gasp_to_metahuman.py`：报告写 `Saved/MV/Log/<日期>/s04_anim/retarget_gasp_to_metahuman.out`，不写源码目录。
- `retarget_gasp_to_standard.py`：报告写 `Saved/MV/Log/<日期>/_retarget_gasp_out.txt`。

## 依赖与边界

- `steps.py` import `unreal`、`workflow._runner.core/ue_helpers`、`ue.report`。
- `dcc_anim.py` import `bpy`；`mv_03_anim_standard.py` 仅 bpy/json/os/sys/argparse/time + `contract.paths`。
- 阶段之间不互相 import；跨阶段编排放 `pipelines/`，只读验收放 `qa/`。

## 已知限制

- `steps.py` 仅验证骨架一致性；根位移未实现。
- `mv_03` 默认 motion 文件可能不存在，干净环境会显式失败，需传 `--motion` 或准备默认资产。
- 没有真实 UE/Blender 运行证据时，导入和重定向只能确认路径/静态契约，不能标为运行时已验证。
- `retarget_gasp_to_metahuman.py` 仍以 UE 内 `unreal` 资产为主；报告落盘逻辑已移到 `Saved/MV`。

# workflow/s03_rig · 角色 Rig 绑定

标准骨架包生成、Rig 标准化（五项检查 + 驱动性验证）、蒙皮指向收敛，以及 ARP Rig Library 解压。为动画阶段提供同骨架资产。

## 关键文件与入口

- `steps.py` — 已接入 `_runner` 的 S2 四动作（`validate` / `inspect` / `correct` / `fix`）。`validate` 与 `inspect` 在磁盘和 UE 中检查标准骨架/网格；`correct` 只在 UE 分支导入 `setup_standard_rig`，调用 `main()` 后重新 `validate`，不再无条件返回 PASS。
- `setup_standard_rig.py` — UE commandlet：`UnrealEditor-Cmd.exe <uproject> -run=pythonscript -script="<本文件>" -unattended -nopause`；建标准骨架包 `/Game/Characters/Rig/MMD/`。模块导入不自动建包，`__main__` 或 `steps.correct` 显式调用 `main()` 才执行。
- `mv_02_rig_standard.py` — Blender 5.3：`blender5.3 -b --factory-startup --python mv_02_rig_standard.py`；五项标准化 + 驱动性验证。输入目录缺失时返回非零，不写“processed=0”报告。
- `dcc_bindings.py` — Blender 蒙皮指向收敛：`blender5.3 -b --factory-startup --python workflow/s03_rig/dcc_bindings.py -- --shot <i>`；主循环 subprocess 段隔离。
- `rig_library_setup.py` — 纯 stdlib：`python rig_library_setup.py [--zip <file>] [--out <dir>] [--force]`；解压 ARP Rig Library zip 成扁平库 + `_index.md`。

## 路径默认值

默认值统一从 `contract.paths` 派生，不依赖固定盘符：

- `mv_02_rig_standard.py`：输入 `<工程>/Assets/mv/workflow/02_Rig`；动作库 `<工程>/Assets/mv/addons/RealMotionPro/AnimationGen/AutoRigAnimations`；报告 `<工程>/Saved/MV/Log/<日期>/s03_rig/mv_02_rig_audit.json`。
- `rig_library_setup.py`：zip `<工程>/Assets/mv/addons/AutoRigPro/Auto-Rig Pro Rig Library.zip`；输出 `<工程>/Assets/mv/pro/lib/rig_library`。
- `steps.py`：标准骨架/网格的磁盘检查根为 `<工程>/Content`；`/Game/...` 路径保持 UE 形式。

## 依赖与边界

- `steps.py` 只在 `correct` 的 UE 分支导入 `setup_standard_rig`；纯 Python 测试用假 `unreal`。
- `dcc_bindings.py` 用 `bpy` + 自举 `import mv_dcc_core as core`；`setup_standard_rig.py` 用 `unreal`；`mv_02_rig_standard.py` 用 `bpy`；`rig_library_setup.py` 纯标准库。
- 阶段之间不互相 import；跨阶段编排放在 `pipelines/`。

## 已知限制

- `mv_02_rig_standard.py` 当前 `02_Rig` 目录没有顶层 `.blend`，真实运行可能 `processed=0`；只保证目录缺失时显式失败。
- `mv_02_rig_standard.py` 的 Apply Scale 只报告不修复；color Standard → WARN；`drive_check` 需要 RealMotion `Baseball Idle` action。
- `rig_library_setup.py` 只处理 `ZIP_PREFIX` 下的扁平文件；只创建不删除。
- 真实 UE/Blender 运行未在本机执行；离线门禁只验证代码与文档契约。

## 验收

```powershell
python -m unittest discover -s Scripts/MV/pipelines/tests -t Scripts/MV -p "test_s03_rig_paths.py" -v
python -m unittest discover -s Scripts/MV/pipelines/tests -t Scripts/MV
python Scripts/MV/pipelines/qa/verify_docs.py
pwsh -NoProfile -File Scripts/MV/verify_mv_full.ps1 -Mode Offline
```

手动验收（需要 UE/Blender）：S2 `correct` 在资产缺失时返回 FAIL、补齐后返回 PASS；`mv_02` 缺输入目录时返回非零；`rig_library_setup --zip/--out` 能覆盖默认值。

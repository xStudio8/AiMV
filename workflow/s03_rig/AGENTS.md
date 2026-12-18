# s03_rig — 绑定阶段

## 职责
检查与适配匹配到的角色资产的绑定（骨骼 / Blendshape / 权重），生成标准骨架包与标准化 Rig 工程。

## 输入
- s02 输出的角色资产包
- `Assets/mv/workflow/02_Rig/*.blend`
- `Assets/mv/addons/RealMotionPro/.../Baseball Idle.blend`
- `Assets/mv/addons/AutoRigPro/Auto-Rig Pro Rig Library.zip`

## 输出
- `/Game/Characters/Rig/MMD/MMD_Standard_Skeleton` 与 `MMD_Standard_Mesh`
- `MV_02_Rig_<角色名>.blend` 与 `Saved/MV/Log/<日期>/s03_rig/mv_02_rig_audit.json`
- 可驱动的角色（带有效绑定）

## 子模块
| 文件 | 单一功能 |
|---|---|
| `steps.py` | S2 四动作；`correct` 调 `setup_standard_rig.main()` 后重新 `validate` |
| `setup_standard_rig.py` | UE commandlet 建标准骨架/网格；带 `__main__` 保护 |
| `mv_02_rig_standard.py` | Blender 五项标准化 + 驱动性验证；路径从 `contract.paths` 派生 |
| `dcc_bindings.py` | Blender 蒙皮指向收敛 |
| `rig_library_setup.py` | 解压 ARP Rig Library 为扁平库 + `_index.md` |

## 路径与边界
- 默认路径只从 `contract.paths` 的 `ASSETS` / `SAVED_MV` / `CONTENT` 派生，不写死盘符。
- `steps.py` 仅在 UE 分支导入 `setup_standard_rig`；非 UE `correct` 返回 FAIL。
- 阶段之间不互相 import；跨阶段编排放 `pipelines/`。
- 不删除源 `.blend`；不修改角色外观（属 s02）。

## 约束
- 资产已带绑定则仅校验，不重新绑定
- 不修改角色外观（属 s02）
- 不把“脚本执行完”当作 PASS；必须重新检查产物

## 验收
- [ ] 骨骼节点完整，Blendshape 通道可驱动
- [ ] 权重无异常变形
- [ ] `S2 correct` 缺资产 FAIL、补齐后 PASS
- [ ] `mv_02` 缺输入目录非零退出，报告写入 `Saved/MV/Log/<日期>/s03_rig/`

```powershell
python -m unittest discover -s Scripts/MV/pipelines/tests -t Scripts/MV -p "test_s03_rig_paths.py" -v
python -m unittest discover -s Scripts/MV/pipelines/tests -t Scripts/MV
python Scripts/MV/pipelines/qa/verify_docs.py
pwsh -NoProfile -File Scripts/MV/verify_mv_full.ps1 -Mode Offline
```

# pipelines/wuwa

## 模块职责

WuWa / ARP 无头 PoC 链：从 WuWa 网格导出 → ARP 绑定 → MMD 权重转移 → 绑定验收 → Paragon 舞蹈重定向，一键编排 + 强验收。产物为 Blender 中间资产，不直接进 UE。

## 关键文件与入口

- `wuwapipe.py` — 共享层 / 单一事实源：产物链路径常量、`route_guard`（ACTIVE / SUPERSEDED / FAILED 路线门禁）、报告层复用 `mv_report` envelope。
- `wuwa_pipeline.py` — 一键编排：`--run` / `--verify` / `--selftest`。每步要求 blender 退出码 0 + stdout `[GENERATOR] PASS` + 本次新写 envelope + `mv_report` 逐项重算 + 磁盘产物新写非空。落 `WUWA_Pipeline_result.json`。
- ACTIVE 链（Blender `-b` 脚本，按序）：
  - `export_wuwa_mesh_fbx.py` — 烘焙静止 A-pose 裸网格，FBX 往返硬门禁（包围盒/顶点数变化即非零退出）。
  - `bind_wuwa_arp_full.py` — ARP 全 ref 骨绑定，补正式 ref_map 未覆盖的 44 根 ref 骨（38 手指 + 6 脚部辅助）。
  - `transfer_mmd_weights.py` — 正解：42→67 语义映射转移 MMD 源权重（KD-tree 最近邻匹配）。
  - `verify_wuwa_arp_bind.py` — 硬验收：包围盒 + 边长比 p99 + 渲染图 + 负例自证。
  - `retarget_paragon_to_arp.py` — 成品动画：Paragon/Manny 160 骨按 rest 朝向换算重定向到 ARP 345 骨。
- `diag_wuwa_arp_bind.py` — 只读诊断（骨名 / 权重 / 静止形状），不判定。
- `fix_wuwa_weights.py` — `SUPERSEDED`，已被 `transfer_mmd_weights.py` 取代，`route_guard` 拒绝执行。
- `make_wuwa_dance.py` — `FAILED_ROUTE`（零重定向已证伪，帧1 p99=4.28），默认拒绝，`--force` 仅复现且写独立命名空间。

## 依赖与边界

全部 Blender 侧脚本 `import bpy`，产物在 `MV/pro/lib/char/WuWa/arp/`；共享层不 import `unreal`，报告走 `mv_report`。编排器是宿主 Python，用 `subprocess` 调 blender。FBX 为中间产物（`FBX_UE_READY=False`），不接 UE。

## 已知限制

- `BLENDER_EXE` 必须指向 Blender 5.2：工程便携的 3.6 / 4.2 不支持 layered action。
- 两条历史路线（`fix_wuwa_weights` / `make_wuwa_dance`）由 `route_guard` 默认拒绝，保留仅作排查证据。
- 共享层留在 PoC 豁免区：doctor 的 `check_rig_module` 只扫 `blender/rig/`，向那里加模块会改变 77/0/0/6 基线。
- `diag_wuwa_arp_bind.py` 硬编码 `D:/Project/VirtualStudio` 与 `D:/Assets` 路径。

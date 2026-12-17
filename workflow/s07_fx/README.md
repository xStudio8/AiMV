# workflow/s07_fx · 特效（planned）

预留目录，待接入。

## 模块职责

特效阶段占位；状态 planned，尚未接入实现与 step。

## 关键文件与入口

- `__init__.py` — 仅 docstring：`阶段 s07_fx: 特效（契约见 ue/stages/registry.py STAGES）`。无 CLI、无 `steps.py`。

## 依赖与边界

- 无任何 import；不 import 其他 sNN 阶段。
- **阶段之间不互相 import**。

## 已知限制

- planned 占位；缺 `steps.py`，`--step all` 跳过，注册表检查报 WARN 不报 FAIL。

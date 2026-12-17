# tests/ue

## 模块职责

UE 侧纯 Python 可测部分：报告 schema、分层约束、spawnable 源码、preflight、pipeline 入口路由。用 fake unreal 模块，不启动 UE。

## 关键文件与入口

- `test_report_schema.py` — `mv-report/v1` envelope 的 write→verify 往返、篡改 payload 被拒、schema 常量锁定。
- `test_layering.py` — AST 扫描：根 shim 只转发到内核模块，`ue/` 不 import `bpy`，分层不越界。
- `test_spawnable_source.py` — 源码文本断言：`ue/spawnable.py` 用 `add_spawnable_from_instance` + possessable 回退，`ue/common.py` 委托给 spawnable。
- `test_preflight.py` — `check_handoff`（空 `mesh_asset` 抛 `PreflightError` 等）与 `check_cache`（读 doctor 报告，缺失 / 校验失败拒绝），用 `tempfile`。
- `test_pipeline_contract.py` — `ue.pipeline` 入口：manifest 路由 + handoff→cfg 映射，注入 fake unreal 到 `sys.modules`。

## 依赖与边界

import `ue.*`、`contract.handoff`、`mv_report`；fake unreal 通过 `sys.modules` 注入（`test_pipeline_contract.py`）。写盘用 `tempfile`。不启动 UE commandlet。

## 已知限制

- `test_spawnable_source.py` 断言源码文本（`assertIn`），重构写法会误报。
- `test_report_schema.py::test_schema_constants_are_locked` 会 pin schema 常量（`REPORT_SCHEMA` / `SCHEMA_VERSION`），schema 升级需同步改测试。
- fake unreal 只覆盖被测试用到的属性，新增 UE API 调用需补 fake。

> 2026-11-29：本目录当前无代码（json_io.py / asset_db.py 未落地），属预留层。跨阶段已共享的能力实际在 `_runner/`（config_steps / ue_helpers）。
# _shared — 共享工具

## 职责
跨阶段共享的通用功能

## 子模块
| 文件 | 单一功能 |
|---|---|
| `json_io.py` | suno_style.json 的读写 / 校验 |
| `asset_db.py` | 资产库查询接口（统一检索逻辑） |

## 约束
- 只提供工具，不包含业务逻辑
- 被各阶段 import，不主动执行

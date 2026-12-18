# workflow/s06_pcg · 程序化生成（thin）

https://dev.epicgames.com/documentation/unreal-engine/pcg-development-guides?lang=zh-CN

## 模块职责

把辅助元素（碎石、草簇、道具等）的散布需求转成 PCG 配置文件；UE 侧按配置跑 PCG 图。
本阶段只产配置与校验，不生成、不修改任何 UE 资产。

## 关键文件与入口

| 文件 | 单一功能 |
|---|---|
| `__init__.py` | 阶段元数据；契约见 `ue/stages/registry.py` 的 `STAGES` |
| `proc_gen.py` | 散布配置校验、构建与原子写盘（纯标准库） |
| `steps.py` | S6 四动作（validate/inspect/correct/fix），骨架由 `workflow/_runner/config_steps.py` 提供 |
| `Docs/建模.md` | 阶段设计说明（历史文档） |

## 配置契约

- 落点：`Scripts/MV/asset/config/<song_id>/proc_config.json`（唯一事实源，不写 `Saved/`）
- schema：`mv-pcg/v1`

| 字段 | 约束 |
|---|---|
| `budget` | 正数，默认 `DEFAULT_BUDGET = 20000`；已有配置优先 |
| `scatters` | 非空数组；每项为对象 |
| `scatters[].count` | 有限正整数（布尔/小数/字符串数字以外的非数字一律拒绝；数字字符串可接受） |
| `scatters[].seed` | 必填且非 `null`（固定随机种子，保证可复现） |
| `scatters[].bounds` | `[min, max]` 两个有限、非布尔数值，且 `min < max` |
| `total_instances` | 各 `count` 之和；超过 `budget` 即 FAIL |

## 四动作

| 动作 | 行为 |
|---|---|
| `validate` | 读当前歌曲配置；缺文件/根节点非对象/缺 `scatters`/字段非法/超预算 → FAIL |
| `inspect` | 只读摘要：`valid`、`total_instances`、`budget`、`scatters`、路径 |
| `correct` | 用 `--scatters`（JSON 数组）生成配置；校验失败 → FAIL 且不落盘 |
| `fix` | 同 `correct`；已有 `proc_config.json` 的 `budget` 优先于默认值 |

预算优先级：显式传参 > 已有配置的 `budget` > `DEFAULT_BUDGET`。
`validate` 读配置里的 `budget`（缺失/`null` 回退默认），因此与 `correct/fix` 的判定一致。

## 失败语义

- 非法配置返回 `(None, data)`，不创建目录、不创建/覆盖 `proc_config.json`。
- 合法配置先写 `proc_config.json.tmp`，再用 `os.replace` 原子替换；写失败清理临时文件并抛 `OSError`。
- 畸形 JSON 值（非数组、布尔计数、NaN 边界等）返回错误列表，不向上抛异常。

## 为什么是 thin

注册表 `status = "thin"`：本阶段只有配置与校验，没有 UE 侧 PCG 图/资产生成实现。
`implemented_by` 已列 `proc_gen.py` 与 `steps.py`；后续接入真实 PCG 资产时再升级状态。

## 验证

```bash
python -m unittest tests.test_s06_pcg_config -v
python -m unittest discover -s Scripts/MV/pipelines/tests -t Scripts/MV
```

## 已知限制

- 只支持单层 `scatters` 数组，不含材质/密度曲线/LOD 等 PCG 参数。
- `bounds` 固定二维；三维体积散布未建模。
- 不校验 `song_id` 与配置目录名是否一致（由调用方传对歌曲）。

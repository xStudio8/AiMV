# s06_pcg — 程序化生成

## 职责

程序化生成辅助元素（粒子、散布物等）的配置与校验；不修改 UE 场景资产。

## 输入

- s05 输出场景
- 歌曲配置目录 `Scripts/MV/asset/config/<song_id>/`
- `--scatters`（correct/fix 时的 JSON 数组）

## 输出

- `Scripts/MV/asset/config/<song_id>/proc_config.json`（schema `mv-pcg/v1`）
- 四动作报告：`Saved/MV/Log/<date>/stages/...`（由 runner 统一落盘）

## 子模块

| 文件 | 单一功能 |
|---|---|
| `__init__.py` | 阶段元数据（注册表契约） |
| `proc_gen.py` | 散布配置校验、构建、原子写盘 |
| `steps.py` | validate/inspect/correct/fix 四动作分发 |
| `Docs/建模.md` | 阶段设计说明 |

## 约束

- 只 import 标准库与本阶段文件；不 import `unreal`、不 import 其他 sNN 阶段。
- 配置落点固定为 `Scripts/MV/asset/config/<song_id>/proc_config.json`，不写第二处。
- 校验失败不得创建、覆盖或部分写入配置文件。
- `count` 为正整数、`seed` 必须固定、`bounds` 为有限二维范围、总数不得超预算。

## 验收

- `validate` 对缺文件、非对象根节点、缺字段、非法字段、超预算均 FAIL。
- `correct/fix` 对非法输入 FAIL 且文件不存在/保持原样。
- 合法输入写出 `mv-pcg/v1` 配置，`validate` PASS。
- `python -m unittest tests.test_s06_pcg_config -v` 全 PASS。

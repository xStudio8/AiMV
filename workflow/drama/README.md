# drama — Blender 影视短剧工作流

12 阶段短剧管线（d00_Plan ~ d11_Grade），由 `registry.py` 三视图驱动：
阶段目录 / 8 步检查点 / 矩阵阶段。引擎（check/fix 调度、VERDICT 解析、
mv-report/v1 envelope）移植自开源影视流程（外部工程，不在本仓），
drama 侧只改数据源（music beats → 对白/逐镜计划）。

## 目录
```
drama/
├── AGENTS.md          模块说明 + 阶段映射 + 边界
├── README.md          本文件
├── registry.py        阶段/检查点/矩阵三视图唯一事实源
├── runner.py          check/fix 调度（blender -b 子进程 + VERDICT 解析）
├── common.py          共享层：SPEC 引用、报告 envelope、对白覆盖率
├── cli.py             Python 入口：registry / steps / doctor 视图
└── tests/             离线单测（不 import bpy/ue）
```

## 快速开始
```bash
# 注册表一致性机判（无 Blender 依赖）
python Scripts/MV/workflow/drama/cli.py registry

# 全量 check / fix（需 blender.exe，MV_BLENDER 或 PATH 解析）
python Scripts/MV/workflow/drama/cli.py steps -Mode check
python Scripts/MV/workflow/drama/cli.py steps -Mode fix -Steps 01,04

# doctor 门禁（registry 三视图 + master 交付规格）
python Scripts/MV/workflow/drama/cli.py doctor

# 矩阵验收 D1~D6（装配/表演/对白/灯光/渲染/交付）
blender -b Assets/mv/pro/drama_master.blend -noaudio --python Scripts/MV/workflow/drama/matrix.py
```

实测环境：Blender 5.3.0（本机 `F:/tool/art/BlenderNPR/blender.EXE`）；
D3 对白覆盖率 <90% 即 FAIL（对白未装配的空 master 会被如实挡住）；
D2 无骨架/动作为 WARN（QA 信号不阻断）。

## 与参考项目的对应
| 参考实现（开源外部工程，不在本仓） | drama 侧 | 改动 |
|---|---|---|
| stages 内的 registry | registry.py | 阶段表换成 d00~d11；music 步换 voice 步 |
| stages 内的 runner | runner.py | master 定位/日志出口改 mv_log 约定 |
| 根 _common | common.py | SPEC 引用本仓 config；sound 覆盖率通用化（voice 复用） |
| 根 cli | cli.py | 只保留 registry/steps/doctor 三个模式 |

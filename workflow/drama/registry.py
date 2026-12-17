# -*- coding: utf-8 -*-
"""短剧阶段/检查点/矩阵三视图的唯一事实源。

结构对齐开源影视流程 stages/registry.py：
  - WORKFLOW_STAGES: 阶段目录清单（d00~d11）
  - CHECKPOINT_STEPS: 4 元组 (id, name, stage_dir, label)，函数名制
    <name>_check.py / <name>_fix.py 幂等对落在 stage_dir 下
  - MATRIX_STAGES: 交付矩阵阶段（D1~D6）
差异：MV 的 music 步换成短剧 voice 步（TTS 对白轨覆盖检查）。
"""
import os

WORKFLOW_STAGES = [
    ("d00_Plan", "分场与逐镜计划"),
    ("d01_Model", "模型标准化"),
    ("d02_Rig", "ARP 绑定产物"),
    ("d03_Physics", "布料与物理缓存"),
    ("d04_Perf", "逐镜表演动画"),
    ("d05_Voice", "对白与口型"),
    ("d06_Set", "摆场与机位"),
    ("d07_Light", "灯光与世界"),
    ("d08_FX", "特效"),
    ("d09_Render", "渲染输出"),
    ("d10_Comp", "合成树"),
    ("d11_Grade", "VSE 装配"),
]

CHECKPOINT_STEPS = [
    ("01", "spec",   "d00_Plan",    "交付规格基准"),
    ("02", "role",   "d01_Model",   "角色素材"),
    ("03", "perf",   "d04_Perf",    "逐镜表演绑定"),
    ("04", "voice",  "d05_Voice",   "对白覆盖率"),
    ("05", "camera", "d06_Set",     "相机与切镜"),
    ("06", "light",  "d07_Light",   "灯光与世界"),
    ("07", "render", "d09_Render",  "渲染输出"),
    ("08", "post",   "d10_Comp",    "合成与输出总线"),
]

UNCHECKED_STAGES = ("d02_Rig", "d03_Physics", "d08_FX", "d11_Grade")

MATRIX_STAGES = [
    "D1_Assembly",
    "D2_RigPerf",
    "D3_Voice",
    "D4_Light",
    "D5_Render",
    "D6_Delivery",
]

CHECKPOINT_STAGE_DIRS = {
    num: stage_dir for num, _name, stage_dir, _label in CHECKPOINT_STEPS
}


class RegistryError(ValueError):
    """注册表视图不一致。"""


def _check(condition, message):
    if not condition:
        raise RegistryError(message)


def validate_registry(root=None, strict=False):
    """校验三视图一致性；root 非空时核对磁盘阶段目录。

    strict=True 时把 UNCHECKED_STAGES 升级为 FAIL（对齐参考项目 doctor 语义）。
    """
    stage_names = [name for name, _label in WORKFLOW_STAGES]
    _check(len(stage_names) == len(set(stage_names)), "WORKFLOW_STAGES 存在重名")
    _check(len(CHECKPOINT_STEPS) == 8, "CHECKPOINT_STEPS 必须恰好 8 步")
    _check(len(MATRIX_STAGES) == 6, "MATRIX_STAGES 必须恰好 6 阶段")
    _check(len(set(MATRIX_STAGES)) == 6, "MATRIX_STAGES 存在重名")

    ids = [row[0] for row in CHECKPOINT_STEPS]
    _check(len(ids) == len(set(ids)), "检查点 id 重复")
    for _num, _name, stage_dir, _label in CHECKPOINT_STEPS:
        _check(stage_dir in stage_names, "检查点 stage_dir 未声明: %s" % stage_dir)
    covered = {d for _n, _na, d, _l in CHECKPOINT_STEPS} | set(UNCHECKED_STAGES)
    for name in stage_names:
        _check(name in covered, "工序目录无归属（既非检查点也未声明 UNCHECKED）: %s" % name)

    if root is not None:
        for name in stage_names:
            _check(os.path.isdir(os.path.join(root, name)), "缺阶段目录: %s" % name)
    if strict and UNCHECKED_STAGES:
        raise RegistryError(
            "strict: 存在无检查点背书阶段: %s" % ", ".join(UNCHECKED_STAGES))
    return True


def registry_payload():
    """供 CLI / 测试消费的 JSON 友好视图。"""
    return {
        "workflow_stages": [list(row) for row in WORKFLOW_STAGES],
        "checkpoint_steps": [list(row) for row in CHECKPOINT_STEPS],
        "matrix_stages": list(MATRIX_STAGES),
        "unchecked_stages": list(UNCHECKED_STAGES),
    }


if __name__ == "__main__":
    validate_registry(os.path.dirname(os.path.abspath(__file__)))
    print("registry OK: stages=%d checkpoints=%d matrix=%d" % (
        len(WORKFLOW_STAGES), len(CHECKPOINT_STEPS), len(MATRIX_STAGES)))

# -*- coding: utf-8 -*-
"""模型入库四件套门禁（参考 Paragon 官方资产范式）。

模块功能：对 Content/Characters/NPR/ 下每个模型目录做文件系统级检查，
要求每套模型具备 Paragon 范式的资产结构：
  必须项（缺失即 FAIL）：Skeleton（*_Skeleton*.uasset）、Material（M_/MI_/material）
  建议项（缺失记 WARN）：PhysicsAsset（*physics*.uasset）、网格体（SK_/SKM_ 前缀）
数据源为磁盘文件名，不打开 uasset，纯 Python 可跑（无 unreal/bpy 依赖）。
⚠ 2026-11-26 资产注册表实测（workflow/s02_model/probe_model_assets.py）：材质实例常以
MaterialInstanceConstant 类、非规范文件名落盘（如 `FBX_000_鞋子`），文件名级
检测不出。故 material 降级为建议项（WARN）；权威判定走 commandlet probe。

用法（Scripts/MV 下）:
  python Scripts/MV/workflow/s02_model/verify_model_intake.py                 # 扫描全部模型目录
  python Scripts/MV/workflow/s02_model/verify_model_intake.py Fritia LanRuo   # 只查指定模型

判定: 本门禁为**快速预检**，全部结果仅 WARN 不阻断——文件名检测不了
以非规范名落盘的 Skeleton/MaterialInstanceConstant（iva 实测误判案例）；
权威判定走 commandlet probe（workflow/s02_model/probe_model_assets.py，资产注册表级）。
报告: <项目>/Saved/MV/Log/<YYYYMMDD>/ModelIntake_verify.txt（走 mv_log 统一出口）。
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MV = os.path.dirname(os.path.dirname(HERE))
if MV not in sys.path:
    sys.path.insert(0, MV)

import mv_log

CONTENT_CHARS = os.path.join(
    os.path.dirname(os.path.dirname(MV)), "Content", "Characters", "NPR")

# 非模型目录（素材/导入中间产物），跳过
SKIP_DIRS = {"FBX", "VMD", "KawaiiPhysicsSample"}

PATTERNS = {
    "skeleton": re.compile(r"_Skeleton", re.I),
    "physics": re.compile(r"physics", re.I),
    "material": re.compile(r"^M_|^MI_|material", re.I),
    "mesh": re.compile(r"^SK_|^SKM_|_SK\."),
}
REQUIRED = ("skeleton",)
RECOMMENDED = ("physics", "mesh", "material")


def scan_model(model_dir):
    """返回该模型目录的资产分类计数 dict。"""
    counts = {k: 0 for k in PATTERNS}
    for root, _dirs, files in os.walk(model_dir):
        for name in files:
            if not name.endswith(".uasset"):
                continue
            for key, pat in PATTERNS.items():
                if pat.search(name):
                    counts[key] += 1
    return counts


def main(argv):
    models = argv or sorted(
        d for d in os.listdir(CONTENT_CHARS)
        if os.path.isdir(os.path.join(CONTENT_CHARS, d)) and d not in SKIP_DIRS)
    lines = ["模型入库四件套门禁  模型数=%d" % len(models), "=" * 60]
    fails = 0
    for name in models:
        path = os.path.join(CONTENT_CHARS, name)
        if not os.path.isdir(path):
            lines.append("[SKIP] %s 目录不存在" % name)
            continue
        c = scan_model(path)
        missing_req = [k for k in REQUIRED if c[k] == 0]
        missing_rec = [k for k in RECOMMENDED if c[k] == 0]
        if missing_req:
            fails += 1
            lines.append("[FAIL] %-14s 缺必须项: %s (skeleton=%d material=%d physics=%d mesh=%d)"
                         % (name, ",".join(missing_req), c["skeleton"], c["material"],
                            c["physics"], c["mesh"]))
        elif missing_rec:
            lines.append("[WARN] %-14s 缺建议项: %s (skeleton=%d material=%d physics=%d mesh=%d)"
                         % (name, ",".join(missing_rec), c["skeleton"], c["material"],
                            c["physics"], c["mesh"]))
        else:
            lines.append("[OK  ] %-14s 四件套齐备 (skeleton=%d material=%d physics=%d mesh=%d)"
                         % (name, c["skeleton"], c["material"], c["physics"], c["mesh"]))
    verdict = "FAIL" if fails else "PASS"
    lines.append("=" * 60)
    lines.append("VERDICT=%s FAIL=%d/%d" % (verdict, fails, len(models)))
    out = mv_log.report_path("ModelIntake_verify.txt")
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))
    print("REPORT=%s" % out)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

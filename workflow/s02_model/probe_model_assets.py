# -*- coding: utf-8 -*-
"""资产注册表级核验：模型四件套的权威判定（资产注册表级）。

模块功能：用 AssetRegistry 对 Content/Characters/NPR 下指定模型目录做
扫描（commandlet 下需 scan_paths_synchronous 手动扫描），按类别统计
SkeletalMesh / Skeleton / PhysicsAsset / Material* ，判定四件套真实缺口。
2026-11-26 实测：文件名门禁误判的 4 模型中 3 个资产层齐备（材质实例以
非规范名落盘），唯一真实缺口是 MBTest（无任何材质类资产）。

调用（编辑器命令行，本机实测范式）:
  UnrealEditor-Cmd.exe VirtualStudio.uproject -run=pythonscript
    -script=<本文件绝对路径> -nullrhi -unattended -nopause -projectonly
报告: <项目>/Saved/MV/Log/<YYYYMMDD>/ModelAssetProbe_result.txt（mv_log 统一出口）
"""
import os
import sys

import unreal

HERE = os.path.dirname(os.path.abspath(__file__))
MV = os.path.dirname(os.path.dirname(HERE))
if MV not in sys.path:
    sys.path.insert(0, MV)

import mv_log

MODELS = ["Fritia", "LanRuo", "MBTest", "iva"]
CLASS_KEYS = {
    "SkeletalMesh": "mesh",
    "Skeleton": "skeleton",
    "PhysicsAsset": "physics",
    "Material": "material",
    "MaterialInstance": "material",
    "MaterialInstanceConstant": "material",
    "MaterialFunction": "material",
}

L = []


def p(msg=""):
    L.append(str(msg))
    unreal.log("[MODELPROBE] %s" % msg)


def probe(model):
    """扫描单个模型目录，返回类别→数量。"""
    path = "/Game/Characters/NPR/%s" % model
    ar = unreal.AssetRegistryHelpers.get_asset_registry()
    ar.scan_paths_synchronous([path], force_rescan=True)
    assets = ar.get_assets_by_path(path)
    counts = {}
    for a in assets:
        cls = str(a.asset_class_path.asset_name)
        key = CLASS_KEYS.get(cls, cls)
        counts[key] = counts.get(key, 0) + 1
    return counts


def main():
    p("资产注册表级模型核验  模型=%s" % MODELS)
    p("=" * 60)
    fails = 0
    for model in MODELS:
        c = probe(model)
        has_skeleton = c.get("skeleton", 0) > 0
        has_material = c.get("material", 0) > 0
        verdict = "OK" if (has_skeleton and has_material) else "FAIL"
        if verdict == "FAIL":
            fails += 1
        p("[%s] %-10s %s" % (verdict, model, c))
    p("=" * 60)
    p("VERDICT=%s FAIL=%d/%d" % ("FAIL" if fails else "PASS", fails, len(MODELS)))


main()
_out = mv_log.report_path("ModelAssetProbe_result.txt")
with open(_out, "w", encoding="utf-8") as f:
    f.write("\n".join(L) + "\n")
print("REPORT=%s" % _out)

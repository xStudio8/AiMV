# -*- coding: utf-8 -*-
r"""_AnimProbe2 PBR 材质状态检查（编辑器内执行）。

检查项：每拆分件 GeometryCache 的材质槽引用 → 是否默认白模
（无贴图参数）/ 已指派 MI（BaseColor 贴图参数存在）。
执行方式（UE 编辑器内）：
  exec(open(r'<MV>/workflow/s02_model/ue_material/ue_pbr_check.py', encoding='utf-8').read())
"""
import os

try:
    import unreal
except ImportError:
    unreal = None
    print("[PBC] WARN 非 UE 环境（语法检查模式）")

GC_DIR = "/Game/MV/_AnimProbe2"
MIC_DIR = "/Game/MV/MaterialTemplates"


def log(m):
    unreal.log("[PBC] %s" % m) if unreal else print("[PBC] %s" % m, flush=True)


def check():
    if unreal is None:
        log("SUMMARY dry_run")
        return
    eal = unreal.EditorAssetLibrary
    assets = eal.list_assets(GC_DIR, recursive=False)
    ok = white = fail = 0
    for ad in assets:
        path = ad.package_name
        base = os.path.basename(path)
        obj = unreal.load_object(None, path)
        if obj is None:
            log("FAIL 加载 %s" % base)
            fail += 1
            continue
        # GeometryCache 材质槽
        mats = obj.get_materials() if hasattr(obj, "get_materials") else []
        if not mats:
            log("%s ⚠ 无材质槽（白模）" % base)
            white += 1
            continue
        all_ok = True
        for m in mats:
            if m is None:
                all_ok = False
                continue
            mic = unreal.MaterialInstanceDynamic.cast(m) or \
                unreal.MaterialInstanceConstant.cast(m)
            if mic is None:
                all_ok = False  # 默认材质（非实例）
                continue
            tex = unreal.MaterialEditingLibrary.get_texture_parameter_value(
                mic, "BaseColor") if hasattr(
                unreal.MaterialEditingLibrary,
                "get_texture_parameter_value") else None
            if tex is None:
                all_ok = False  # 实例但无 BaseColor 贴图
        if all_ok:
            ok += 1
            log("✓ %s 材质正常" % base)
        else:
            white += 1
            log("✗ %s 白模/贴图缺失" % base)
    log("SUMMARY ok=%d white=%d fail=%d" % (ok, white, fail))


check()

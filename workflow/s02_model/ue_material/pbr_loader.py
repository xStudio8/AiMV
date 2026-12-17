# -*- coding: utf-8 -*-
r"""Auto PBR Loader（整合 UnrealMaterialGeneration MIT 扫描机制）。

扫贴图文件夹 → 按拆分件名分组 → 按类型选母材质（PBR/NPR）→ 生成
MIC 连通道 → 指派 GeometryCache/StaticMesh。
本工程命名：SourMiku-<部件名>.png（MMD 单贴图风格，每件一张
BaseColor 主贴图；与 UnrealMaterialGeneration 的 _D/_N 后缀组不同，
扫描规则按「SourMiku-<件>」分组适配）。
执行方式（UE 编辑器内）：
  exec(open(r'<MV>/workflow/s02_model/ue_material/pbr_loader.py', encoding='utf-8').read())
"""
import os
import sys

from contract.paths import ASSETS

try:
    import unreal
except ImportError:
    unreal = None
    print("[PBR] WARN 非 UE 环境（语法检查模式）")

CHAR_DIR = "/Game/MV/_AnimProbe2"           # 角色网格（GeometryCache）
TEX_SRC = os.environ.get("MV_TEX_SRC") or os.path.join(
    ASSETS, "mv", "pro", "lib", "char", "SourMiku", "outfit_night")
TPL_DIR = "/Game/MV/MaterialTemplates"
CHAR_PREFIX = "SourMiku-"

# 部件类型 → 母材质（NPR 目类/装饰件，PBR 主体件）
NPR_PARTS = ("目", "瞳", "白", "涙", "HL", "绿光")


def log(m):
    unreal.log("[PBR] %s" % m) if unreal else print("[PBR] %s" % m, flush=True)


def scan_parts(tex_src, prefix):
    """扫贴图目录 → {部件名: 贴图路径}（UnrealMaterialGeneration 扫描
    思想：同前缀文件按后缀分组——本工程每组只有一张 BaseColor 主贴图）。"""
    parts = {}
    for f in os.listdir(tex_src):
        if not f.lower().endswith((".png", ".jpg")):
            continue
        stem = os.path.splitext(f)[0]
        if not stem.startswith(prefix):
            continue
        part = stem[len(prefix):].lower()
        parts[part] = os.path.join(tex_src, f)
    return parts


def import_tex(at, png, name):
    dst = "%s/T_%s" % (TPL_DIR, name)
    if unreal.EditorAssetLibrary.does_asset_exist(dst):
        return unreal.load_object(None, dst)
    return at.import_asset(png, unreal.Texture2D,
                           name="T_" + name, package_path=TPL_DIR)


def load_or_make_master(at, eal, npr):
    """母材质加载（P1-9：缺失报错退出——空母材质致 MIC 全白模）。"""
    name = "M_NPR" if npr else "M_PBR"
    path = "%s/%s" % (TPL_DIR, name)
    if eal.does_asset_exist(path):
        return eal.load_asset(path)
    log("FAIL 母材质缺失 %s——先跑 ue_material_templates.py" % name)
    sys.exit(1)


def assign(gc, mat):
    """GeometryCache 全 section 指派（StaticMesh 兜底）。"""
    if hasattr(gc, "get_num_materials"):
        for i in range(gc.get_num_materials()):
            gc.set_material(i, mat)
    elif hasattr(gc, "set_material"):
        gc.set_material(0, mat)


def main():
    if unreal is None:
        log("SUMMARY dry_run（UE 环境外）")
        return
    at = unreal.AssetToolsHelpers.get_asset_tools()
    eal = unreal.EditorAssetLibrary

    parts = scan_parts(TEX_SRC, CHAR_PREFIX)
    log("扫贴图 %d 件（%s）" % (len(parts), TEX_SRC))
    n = 0
    for part, png in sorted(parts.items()):
        npr = any(k in part for k in ("目", "瞳", "白", "涙", "hl", "绿光"))
        mat_name = ("MI_%s_%s" % (CHAR_PREFIX.rstrip("-"), part))
        parent = load_or_make_master(at, eal, npr)
        mic_path = "%s/MI_%s_%s" % (TPL_DIR, CHAR_PREFIX.rstrip("-"), part)
        if eal.does_asset_exist(mic_path):
            mic = eal.load_asset(mic_path)
        else:
            mic = at.create_asset(os.path.basename(mic_path), TPL_DIR,
                                  unreal.MaterialInstanceConstant,
                                  unreal.MaterialInstanceConstantFactoryNew())
        unreal.MaterialEditingLibrary.set_material_instance_parent(mic,
                                                                   parent)
        tex = import_tex(at, png, part)
        unreal.MaterialEditingLibrary.set_texture_parameter_value(
            mic, "BaseColor", tex)
        eal.save_asset(mic_path, only_dirty=False)
        # 指派到角色网格（GeometryCache/StaticMesh）
        gc_path = "%s/%s" % (CHAR_DIR, CHAR_PREFIX + part)
        gc = unreal.load_object(None, gc_path)
        if gc is None:
            gc = unreal.load_object(None, "%s.SourMiku-%s"
                                    % (CHAR_DIR, part))
        if gc is None:
            log("WARN 网格未找到 %s" % part)
            continue
        assign(gc, mat=mic)
        n += 1
        log("MIC %s ← %s（%s）" % (mic_path, os.path.basename(png),
                                   "NPR" if npr else "PBR"))
    log("SUMMARY parts=%d assigned=%d" % (len(parts), n))


if __name__ == "__main__":
    main()

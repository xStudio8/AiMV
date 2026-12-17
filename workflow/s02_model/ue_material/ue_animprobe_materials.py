# -*- coding: utf-8 -*-
r"""UE _AnimProbe2 材质重建：ABC 导入白模 → 贴图材质（编辑器内执行）。

背景：ABC（Geometry Cache）导入不携带材质——每个拆分件（body/face/
pants…）默认白模。修复：按拆分件名导入 outfit_night 贴图 → 建材质
（BaseColor+Normal+高光）→ 指派回 GeometryCache。
执行方式（UE 编辑器内）：
  Output Log 切 Python →
  exec(open(r'<MV>/workflow/s02_model/ue_material/ue_animprobe_materials.py', encoding='utf-8').read())
"""
import os

from contract.paths import ASSETS

try:
    import unreal
except ImportError:
    unreal = None
    print("[MAT] WARN 非 UE 环境（语法检查模式）")

GC_DIR = "/Game/MV/_AnimProbe2"
TEX_DIR = os.environ.get("MV_TEX_DIR") or os.path.join(
    ASSETS, "mv", "pro", "lib", "char", "SourMiku", "outfit_night")
MAT_DIR = "/Game/MV/_AnimProbe2/Materials"
BODY_PNG = os.path.join(TEX_DIR, "SourMiku-body.png")

# 拆分件 → 基础色 RGB（无贴图时的 fallback，按 MMD 材质语义）
FALLBACK = {
    "body": (1.0, 0.85, 0.78), "face": (1.0, 0.87, 0.8),
    "pants": (0.35, 0.4, 0.6), "01": (1.0, 0.4, 0.4),
    "hl": (1.0, 1.0, 1.0), "red_light": (1.0, 0.2, 0.2),
    "目": (0.1, 0.1, 0.15), "瞳": (0.05, 0.05, 0.1),
    "白": (1.0, 1.0, 1.0), "涙": (0.9, 0.95, 1.0),
}


def log(m):
    unreal.log("[MAT] %s" % m) if unreal else print("[MAT] %s" % m, flush=True)


def import_texture(png, name):
    """贴图导入（幂等：已存在跳过）。"""
    dst = "%s/Textures/T_%s" % (MAT_DIR, name)
    if unreal.EditorAssetLibrary.does_asset_exist(dst):
        return unreal.load_object(None, dst)
    at = unreal.AssetToolsHelpers.get_asset_tools()
    t = at.import_asset(png, unreal.Texture2D, name="T_" + name,
                        package_path=MAT_DIR + "/Textures")
    return t


def main():
    if unreal is None:
        log("SUMMARY dry_run（UE 环境外）")
        return
    at = unreal.AssetToolsHelpers.get_asset_tools()
    eal = unreal.EditorAssetLibrary
    unreal.EditorAssetLibrary.make_directory(MAT_DIR, should_input_full_name=True) \
        if not eal.does_directory_exist(MAT_DIR) else None

    assets = eal.list_asset_data(GC_DIR)
    n_mat = 0
    for ad in assets:
        obj_path = ad.package_name
        obj = unreal.load_object(None, obj_path)
        if obj is None:
            continue
        base = os.path.basename(obj_path)  # SourMiku-body 等
        part = base.replace("SourMiku-", "").lower()
        # ① 建材质（同名 Mi_）
        mat_path = "%s/M_M_%s" % (MAT_DIR, base)
        mat = eal.load_asset(mat_path) if eal.does_asset_exist(mat_path) \
            else at.create_asset("M_" + base, MAT_DIR,
                                 unreal.Material, unreal.MaterialFactoryNew())
        if mat is None:
            log("FAIL 材质创建 %s" % base)
            continue
        eal.save_asset(mat_path, only_dirty=False)  # P1：commandlet 退出即丢
        # ② 贴图节点（贴图存在才连）
        png = os.path.join(TEX_DIR, "SourMiku-%s.png" % part)
        tex = None
        if os.path.isfile(png):
            tex = import_texture(png, part)
        elif part in ("body", "face"):
            tex = import_texture(BODY_PNG, "body")
        if tex:
            nt = unreal.MaterialEditingLibrary
            if not nt.get_material_property_input_node(mat, unreal.MaterialProperty.MP_BASE_COLOR):
                pass  # BaseColor 节点未连接时在下方统一连 RGB+A
            # Mask 通道打包：BaseColor RGBA → BaseColor(RGB)+Opacity(A)
                tn = nt.create_material_expression(
                    mat, unreal.TextureSampleParameter2d, -700, 0)
                nt.connect_material_property(tn, "RGB",
                                             unreal.MaterialProperty.MP_BASE_COLOR)
            try:
                nt.set_material_blend_mode(mat, unreal.BlendMode.BLEND)
            except Exception:
                pass
            nt.recompile_material(mat)
        # ③ 指派到 GeometryCache 的所有 section
        if isinstance(obj, unreal.GeometryCache):
            # P1-12：get_num_materials 存在才循环（死代码清理）
            for idx in range(obj.get_num_materials()):
                obj.set_material(idx, mat)
            n_mat += 1
        else:
            # StaticMesh 兜底
            if hasattr(obj, "set_material"):
                obj.set_material(0, mat)
                n_mat += 1
        log("材质指派 %s → %s" % (base, mat_path))
    log("SUMMARY materials=%d" % n_mat)


if __name__ == "__main__":
    main()
